import sqlite3
import sys
import time
from dataclasses import replace
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from string import Formatter
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Chat, Message, PhotoSize, Update, User

import ai as ai_module
from ai import AI, AIError, trim, unpack
from config import Config
from db import DB, now
from locales import TEXTS
from protection import FloodGuard, hide_personal
from handlers import HOOKS, MEME_VARIANTS, MEMES, STASH, Service, router

ADMIN, USER = 1, 42


class FakeTelegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls, self.next_id, self.broken_photos = [], 1000, False

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name == "SendPhoto" and self.broken_photos:
            raise TelegramBadRequest(method, "bad photo")
        if name in ("SendMessage", "SendDocument", "SendPhoto"):
            self.next_id += 1
            photo = [PhotoSize(file_id="cached", file_unique_id="u", width=1, height=1)] if name == "SendPhoto" else None
            return Message(message_id=self.next_id, date=datetime.now(), chat=Chat(id=method.chat_id, type="private"),
                           photo=photo)
        if type(method).__name__ == "GetMe":
            return User(id=1, is_bot=True, first_name="CURIO", username="test_bot")
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


class FakeAI:
    def __init__(self):
        self.fail, self.seen, self.text = False, [], "Pick one! [[Riddle | Quiz | Story]]"

    async def reply(self, system, history):
        self.seen.append((system, [dict(m) for m in history]))
        if self.fail:
            raise AIError("down")
        return self.text, 1500


class BotTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tg, self.ai = FakeTelegram(), FakeAI()
        self.db = DB(":memory:", "salt")
        bot = Bot("1:test", session=self.tg)
        cfg = Config("1:test", "salt", frozenset({ADMIN}), "gemini", "k", ["m"], ":memory:", 20, 200)
        self.service = Service(bot, self.db, self.ai, cfg)
        self.dp = Dispatcher(service=self.service)
        router._parent_router = None
        self.dp.include_router(router)
        self.bot, self.n = bot, 0
        self.uid = self.db.uid(USER)
        self.date = 1  # Telegram sends date 0 for messages too old to edit

    async def asyncTearDown(self):
        self.db.con.close()

    def _message(self, user, text):
        return {"message_id": self.n, "date": self.date, "chat": {"id": user, "type": "private"},
                "from": {"id": user, "is_bot": False, "first_name": "T"}, "text": text}

    async def say(self, text, user=USER):
        self.n += 1
        update = {"update_id": self.n, "message": self._message(user, text)}
        await self.dp.feed_update(self.bot, Update.model_validate(update))

    async def tap(self, data, user=USER):
        self.n += 1
        update = {"update_id": self.n, "callback_query": {
            "id": "1", "from": {"id": user, "is_bot": False, "first_name": "T"},
            "chat_instance": "1", "data": data, "message": self._message(user, "x")}}
        await self.dp.feed_update(self.bot, Update.model_validate(update))

    def sent(self):
        """Everything the person was sent, including captions under pictures."""
        return [m.text if type(m).__name__ == "SendMessage" else m.caption
                for m in self.tg.calls if type(m).__name__ in ("SendMessage", "SendPhoto")]

    def photos(self):
        return [m for m in self.tg.calls if type(m).__name__ == "SendPhoto"]

    def buttons(self):
        """Labels and data of the inline buttons under the last message."""
        last = [m for m in self.tg.calls if type(m).__name__ in ("SendMessage", "SendPhoto")][-1]
        return {b.text: b.callback_data for row in last.reply_markup.inline_keyboard for b in row}

    async def join(self, user=USER, lang="en"):
        await self.say("/start", user)
        await self.tap(f"lang:{lang}", user)
        await self.tap(f"consent:yes:{lang}", user)
        await self.tap("int:science", user)
        await self.tap("int_done", user)

    async def test_nothing_happens_before_consent(self):
        await self.say("hello")
        self.assertEqual(self.ai.seen, [])
        self.assertIsNone(self.db.user(self.uid))
        self.assertIn("Are you in?", self.sent()[-1])

    async def test_full_session(self):
        await self.join()
        await self.say("😴 I'm bored")
        await self.tap("mood:learn")
        self.assertIn("science", self.ai.seen[0][0])
        for text in ("A", "42", "why?"):
            await self.say(text)
        await self.tap("else:1")
        await self.tap("fin:1")
        await self.tap("fin:1")
        await self.tap("rate:1:5")
        await self.tap("rate:1:1")
        await self.tap("again:1:yes")
        await self.tap("again:1:no")
        row = self.db.session(1, self.uid)
        self.assertEqual((row["messages"], row["rerolls"], row["rating"], row["would_return"], row["end_reason"]),
                         (3, 1, 5, "yes", "finish"))
        self.assertEqual(sum("How was it?" in x for x in self.sent()), 1)
        roles = [m["role"] for m in self.ai.seen[-1][1]]
        self.assertEqual(roles, ["user", "assistant"] * 4 + ["user"])
        dump = "\n".join(self.db.con.iterdump())
        self.assertNotIn("why?", dump)
        self.assertNotIn("'42'", dump)

    async def test_whole_flow_in_each_language(self):
        for user, lang in ((101, "ru"), (102, "kk")):
            texts = TEXTS[lang]
            await self.join(user, lang)
            self.assertIn(texts["ready"], self.sent())
            await self.say(texts["bored"], user)
            self.assertEqual(self.sent()[-1], texts["pick_mood"])
            await self.tap("mood:fun", user)
            self.assertIn({"ru": "Russian", "kk": "Kazakh"}[lang], self.ai.seen[-1][0])
            sid = self.service.live[self.db.uid(user)].id
            await self.tap(f"fin:{sid}", user)
            self.assertEqual(self.sent()[-1], texts["rate"])
            await self.tap(f"rate:{sid}:5", user)
            self.assertEqual(self.sent()[-1], texts["ask_again"])
            await self.tap(f"again:{sid}:yes", user)
            self.assertTrue(self.sent()[-1].startswith(texts["thanks"]))

    async def test_language_is_not_saved_before_consent(self):
        await self.say("/start")
        await self.tap("lang:kk")
        self.assertEqual(self.sent()[-1][:5], TEXTS["kk"]["consent"][:5])
        self.assertIsNone(self.db.user(self.uid))

    async def test_switching_language_mid_session(self):
        await self.join()
        await self.say("hi")
        await self.tap("lang:ru")
        self.ai.fail = True
        await self.say("привет")
        self.assertIn("Russian", self.ai.seen[-1][0])
        self.assertIn("из моих запасов", self.sent()[-1])
        self.assertIn("Reply in Russian", self.ai.seen[-1][1][-1]["content"])
        await self.say("ещё")
        self.assertEqual(self.ai.seen[-1][1][-1]["content"], "ещё")
        self.assertEqual(self.db.session(1, self.uid)["messages"], 3)

    async def test_buttons_work_on_old_messages(self):
        self.date = 0
        await self.join()
        await self.tap("time:fun:30")  # sent by a version that asked about time
        await self.tap("fin:1")
        await self.tap("rate:1:4")
        await self.tap("repl:1:no")
        self.assertEqual(self.db.session(1, self.uid)["rating"], 4)
        self.assertEqual(self.db.interests(self.uid), ["science"])

    async def test_free_text_starts_session(self):
        await self.join()
        await self.say("tell me about whales")
        self.assertEqual(self.db.session(1, self.uid)["messages"], 1)

    async def test_ai_down_uses_stash_then_reveals_answer(self):
        await self.join()
        self.ai.fail = True
        await self.say("hi")
        self.assertIn("stash", self.sent()[-1])
        await self.say("a map?")
        self.assertIn("The answer:", self.sent()[-1])
        self.assertEqual(self.db.stats()["ai_fail"], 2)

    async def test_idle_session_closes_once(self):
        await self.join()
        await self.say("hi")
        await self.service.close_idle()
        self.assertTrue(self.service.live)
        self.service.live[self.uid].last_seen = time.monotonic() - 21 * 60
        await self.service.close_idle()
        await self.service.close_idle()
        self.assertEqual(self.db.session(1, self.uid)["end_reason"], "idle")
        self.assertEqual(sum("You vanished" in x for x in self.sent()), 1)

    async def test_delete_erases_everything(self):
        await self.join()
        await self.say("hi")
        await self.tap("del:yes")
        for table in ("users", "sessions", "events", "badges", "reminders"):
            self.assertEqual(self.db.con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    async def test_cannot_rate_someone_elses_session(self):
        await self.join()
        await self.say("hi")
        await self.tap("rate:1:1", user=77)
        self.assertIsNone(self.db.session(1, self.uid)["rating"])

    async def test_admin_commands(self):
        await self.join()
        before = len(self.tg.calls)
        await self.say("/stats")
        await self.say("/export")
        self.assertEqual(len(self.tg.calls), before)
        await self.say("/stats", user=ADMIN)
        self.assertIn("Participants: 1", self.sent()[-1])
        await self.say("/export", user=ADMIN)
        self.assertEqual(sum(type(c).__name__ == "SendDocument" for c in self.tg.calls), 3)

    async def test_daily_limit(self):
        await self.join()
        with patch.object(self.service.db, "replies_today", return_value=200):
            await self.say("hi")
        self.assertEqual(self.ai.seen, [])

    async def test_total_limit_stops_everyone_and_alerts_admin_once(self):
        self.service.config = replace(self.service.config, total_limit=2)
        await self.join()
        for text in ("one", "two", "three"):
            await self.say(text)
        self.assertEqual(len(self.ai.seen), 2)
        self.assertEqual(self.sent()[-1], TEXTS["en"]["limit_all"])
        self.assertEqual(sum("TOTAL_DAILY_LIMIT" in x for x in self.sent()), 1)
        await self.tap("del:yes")
        await self.join()
        await self.say("again")
        self.assertEqual(len(self.ai.seen), 2)

    async def test_invite_only(self):
        self.service.config = replace(self.service.config, invite_code="abc")
        closed = TEXTS["en"]["invite_only"]
        for action in (self.say("/start"), self.say("/start nope"), self.say("hello"),
                       self.tap("lang:en"), self.tap("consent:yes:en"), self.tap("consent:yes:en:nope")):
            await action
            self.assertEqual(self.sent()[-1], closed)
        self.assertIsNone(self.db.user(self.uid))
        await self.say("/start abc")
        buttons = self.tg.calls[-1].reply_markup.inline_keyboard[0]
        self.assertEqual(buttons[0].callback_data, "consent:yes:en:abc")
        await self.tap(self.tg.calls[-1].reply_markup.inline_keyboard[1][0].callback_data)
        await self.tap(self.tg.calls[-1].reply_markup.inline_keyboard[0][0].callback_data)
        self.assertTrue(self.db.has_consent(self.uid))
        self.service.config = replace(self.service.config, invite_code="changed")
        await self.say("hello")
        self.assertEqual(len(self.ai.seen), 1)
        await self.say("/start", user=ADMIN)
        self.assertIn("Are you in?", self.sent()[-1])
        await self.say("/invite", user=ADMIN)
        self.assertIn("?start=changed", self.sent()[-1])

    async def test_first_minute(self):
        """Consent, one warm-up question, a mood and a game: every step is a single tap."""
        await self.say("/start")
        self.assertEqual(len(self.photos()), 1)
        await self.tap("consent:yes:en")
        self.assertIn("one lie", self.sent()[-1])
        self.assertEqual(self.ai.seen, [])  # the warm-up needs no AI, so it is instant
        number = int(self.buttons()["1"].split(":")[1])
        await self.tap(f"hook:{number}:1:{HOOKS[number]['lie']}")
        self.assertIn("Yep", self.sent()[-1])
        self.assertEqual(len(self.photos()), 2)
        await self.tap(self.buttons()["🔥 One more"])
        turn = self.buttons()["1"].split(":")[1:3]
        self.assertEqual(turn, [str((number + 1) % len(HOOKS)), "2"])
        await self.tap(f"hook:{number}:3:0")
        self.assertIn("Nope", self.sent()[-1])
        self.assertEqual(self.buttons(), {"🎮 Pick a game": "moods"})
        await self.tap("moods")
        await self.tap("mood:any")
        self.assertIn(self.db.session(1, self.uid)["mood"], TEXTS["en"]["moods"])
        self.assertEqual(self.sent()[-1], "Pick one!")
        self.assertEqual(list(self.buttons())[:3], ["Riddle", "Quiz", "Story"])

    async def test_answer_buttons(self):
        await self.join()
        await self.tap("mood:fun")
        first = self.buttons()["Quiz"]
        await self.tap(first)
        self.assertEqual(self.ai.seen[-1][1][-1], {"role": "user", "content": "Quiz"})
        edits = [c for c in self.tg.calls if type(c).__name__ == "EditMessageText"]
        self.assertEqual(edits[-1].text, "Pick one!\n\n👉 Quiz")
        await self.tap(first)  # an old button does nothing
        self.assertEqual(len(self.ai.seen), 2)
        self.assertEqual(self.db.session(1, self.uid)["messages"], 1)
        await self.tap("fin:1")
        self.assertEqual(self.db.stats()["tried"], 1)
        await self.tap(first)
        self.assertEqual(self.sent()[-1], TEXTS["en"]["session_over"])
        self.assertNotIn("Quiz", "\n".join(self.db.con.iterdump()))

    async def test_memes_are_spaced_out_cached_and_optional(self):
        await self.join()
        before = len(self.photos())
        self.ai.text = "Right! ((wow))"
        for _ in range(5):
            await self.say("hi")
        self.assertEqual(self.sent()[-1], "Right!")
        photos = self.photos()[before:]
        self.assertEqual(len(photos), 2)
        self.assertEqual(photos[1].photo, "cached")
        self.tg.broken_photos = True
        for _ in range(3):
            await self.say("hi")
        self.assertEqual(self.sent()[-1], "Right!")  # the text still arrives
        self.tg.broken_photos = False
        self.service.config = replace(self.service.config, memes=False)
        before = len(self.photos())
        for _ in range(5):
            await self.say("hi")
        self.assertEqual(len(self.photos()), before)

    async def test_would_return_is_asked_once(self):
        await self.join()
        for sid, question in ((1, "ask_again"), (2, "ask_replaced")):
            await self.say("hi")
            await self.tap(f"fin:{sid}")
            await self.tap(f"rate:{sid}:5")
            self.assertEqual(self.sent()[-1], TEXTS["en"][question])
            await self.tap(f"{'again' if sid == 1 else 'repl'}:{sid}:yes")
        await self.say("/stats", user=ADMIN)
        self.assertIn("Would use CURIO again: 1/1", self.sent()[-1])
        self.assertIn("Tried an activity: 1 people", self.sent()[-1])

    async def test_low_rating_asks_why(self):
        await self.join()
        await self.say("hi")
        await self.tap("fin:1")
        await self.tap("rate:1:2")
        self.assertEqual(self.sent()[-1], TEXTS["en"]["ask_reason"])
        await self.tap("why:1:boring")
        await self.tap("why:1:hard")
        self.assertEqual(self.sent()[-1], TEXTS["en"]["ask_again"])
        self.assertEqual(self.db.session(1, self.uid)["low_reason"], "boring")
        await self.say("/stats", user=ADMIN)
        self.assertIn("Boring 1", self.sent()[-1])

    async def test_challenge_and_streak(self):
        await self.join()
        yesterday = (datetime.fromisoformat(now()) - timedelta(days=1)).isoformat()
        self.db.con.execute("INSERT INTO events(ts,uid,type) VALUES(?,?,'message')", (yesterday, self.uid))
        await self.tap("challenge")
        self.assertIn("The challenge:", self.ai.seen[0][1][0]["content"])
        self.assertEqual(self.db.session(1, self.uid)["mood"], "challenge")
        for data in ("fin:1", "rate:1:5", "again:1:yes"):
            await self.tap(data)
        self.assertIn("Days in a row: 2", self.sent()[-1])
        self.assertNotIn("badge", self.sent()[-1])  # nothing was written in that session
        self.service.config = replace(self.service.config, streaks=False)
        await self.say("/challenge")
        self.assertEqual(len(self.ai.seen), 1)

    async def test_badges_progress_and_reminder_offer(self):
        await self.join()
        for sid in (1, 2):
            await self.say("hi")
            for data in (f"fin:{sid}", f"rate:{sid}:5", f"{'again' if sid == 1 else 'repl'}:{sid}:yes"):
                await self.tap(data)
        self.assertEqual(sum("New badge" in x for x in self.sent()), 1)
        self.assertEqual(sum("nudge" in x for x in self.sent()), 1)
        await self.say("/me")
        self.assertIn("Sessions: 2", self.sent()[-1])
        self.assertIn("Badges (1/6)", self.sent()[-1])
        self.assertIn("🔒 Unstoppable", self.sent()[-1])

    def test_streak_survives_until_midnight(self):
        def on(*days):
            self.db.con.execute("DELETE FROM events")
            for day in days:
                self.db.con.execute("INSERT INTO events(ts,uid,type) VALUES(?,'u','message')", (f"2026-12-{day}T10:00",))
            with patch("db.now", return_value="2026-12-20T12:00:00+05:00"):
                progress = self.db.progress("u")
            return progress["streak"], progress["best"]

        self.assertEqual(on(18, 19, 20), (3, 3))
        self.assertEqual(on(18, 19), (2, 2))
        self.assertEqual(on(10, 11, 12, 18), (0, 3))
        self.assertEqual(on(), (0, 0))

    async def test_reminders_are_opt_in_and_give_up(self):
        async def evening(day, time="19:05:00"):
            before = len(self.sent())
            with patch("db.now", return_value=f"2030-01-{day:02}T{time}+05:00"), \
                    patch("handlers.now", return_value=f"2030-01-{day:02}T{time}+05:00"):
                await self.service.send_reminders()
                await self.service.send_reminders()
            return self.sent()[before:]

        await self.join()
        self.assertEqual(await evening(1), [])
        await self.tap("remind:on")
        self.assertEqual(await evening(1, "18:59:00"), [])
        self.assertEqual(await evening(1, "23:30:00"), [])
        for day in (2, 3, 4):
            self.assertEqual(await evening(day), [TEXTS["en"]["reminder"]])
        self.assertEqual(await evening(5), [TEXTS["en"]["reminder_last"]])
        self.assertEqual(await evening(6), [])
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM reminders").fetchone()[0], 0)

    async def test_no_reminder_after_a_visit(self):
        await self.join()
        await self.tap("remind:on")
        self.db.con.execute("INSERT INTO events(ts,uid,type) VALUES('2030-01-02T10:00:00+05:00',?,'message')", (self.uid,))
        with patch("db.now", return_value="2030-01-02T19:05:00+05:00"), \
                patch("handlers.now", return_value="2030-01-02T19:05:00+05:00"):
            self.assertEqual(self.db.reminders_due(), [])
        self.assertNotIn("reminders.csv", self.db.export())
        stored = self.db.con.execute("SELECT chat_id FROM reminders").fetchone()[0]
        self.assertNotIn(str(USER), (stored, ))
        with patch("db.now", return_value="2030-01-03T19:05:00+05:00"):
            self.assertEqual(self.db.reminders_due(), [(self.uid, USER, 1)])
        await self.tap("remind:off")
        self.assertFalse(self.db.reminder_on(self.uid))

    async def test_flood_is_muted_with_one_warning(self):
        await self.join()
        guard = FloodGuard(per_minute=5)
        self.dp.message.outer_middleware(guard)
        for _ in range(12):
            await self.say("hi")
        self.assertEqual(len(self.ai.seen), 5)
        self.assertEqual(sum("that's fast" in x for x in self.sent()), 1)
        await self.say("/start", user=77)
        self.assertIn("Are you in?", self.sent()[-1])
        guard.muted[USER] = 0
        await self.say("hi")
        self.assertEqual(len(self.ai.seen), 6)

    async def test_personal_details_do_not_reach_the_ai(self):
        await self.join()
        await self.say("write to me: me.x@mail.kz")
        self.assertEqual(self.ai.seen[-1][1][-1]["content"], "write to me: [hidden]")

    async def test_export_does_not_identify_people(self):
        await self.join()
        await self.say("hi")
        text = b"".join(self.db.export().values()).decode("utf-8-sig", "ignore")
        self.assertNotIn(self.uid, text)
        self.assertIn("P1", text)
        self.assertNotRegex(text, r"\d\d:\d\d:\d\d")

    async def test_digest_once_a_day(self):
        await self.join()
        await self.say("hi")
        with patch("db.now", return_value=now()[:11] + "20:59:00+05:00"):
            await self.service.send_digest()
        self.assertFalse(any("CURIO today" in x for x in self.sent()))
        with patch("db.now", return_value=now()[:11] + "21:00:10+05:00"):
            await self.service.send_digest()
            await self.service.send_digest()
        digests = [x for x in self.sent() if "CURIO today" in x]
        self.assertEqual(len(digests), 1)
        self.assertIn("People: 1 (new: 1)", digests[0])

    async def test_return_metric_counts_days(self):
        self.db.give_consent("u")
        for day in ("01", "02", "03"):
            self.db.con.execute("INSERT INTO events(ts,uid,type) VALUES(?,?,?)",
                                (f"2026-12-{day}T10:00:00+05:00", "u", "session_start"))
        self.assertEqual(self.db.stats()["returned"], 1)
        self.assertEqual(self.db.stats({"u"})["returned"], 0)


class PrivacyTest(unittest.TestCase):
    def test_hide_personal(self):
        for text in ("a.b@mail.kz", "+7 701 123 45 67", "87011234567", "8 (701) 123-45-67",
                     "4400 1234 5678 9010", "990101300123", "@some_user"):
            self.assertEqual(hide_personal(f"x {text} y"), "x [hidden] y", text)
        for text in ("2", "50 tenge", "1 000 000 000", "3.14159265358979", "1, 1, 2, 3, 5, 8, 13, 21", "in 1991-2026"):
            self.assertEqual(hide_personal(text), text)

    def test_delete_reaches_backups(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "curio.db"
            db = DB(str(path), "s")
            for uid in ("gone-person", "other-person"):
                db.give_consent(uid)
            db.set_reminder("gone-person", 123456789)
            db.con.execute("UPDATE reminders SET chat_id='123456789'")
            db.con.close()
            db = DB(str(path), "s")  # makes the last-start copy and encrypts the old plain ID
            self.assertNotEqual(db.con.execute("SELECT chat_id FROM reminders").fetchone()[0], "123456789")
            db.daily_backup()
            self.assertEqual(len(list((Path(folder) / "backups").glob("*.db"))), 2)
            db.delete_user("gone-person")
            db.con.close()
            for file in Path(folder).rglob("*.db*"):
                self.assertNotIn(b"gone-person", file.read_bytes(), file.name)
            self.assertIn(b"other-person", path.read_bytes())


class LocaleTest(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        def shape(value):
            if isinstance(value, dict):
                return {k: shape(v) for k, v in value.items()}
            return sorted(field for _, field, _, _ in Formatter().parse(value) if field)

        for lang, texts in TEXTS.items():
            self.assertEqual(shape(texts), shape(TEXTS["en"]), lang)
            self.assertTrue(STASH[lang])
            for hook in HOOKS:
                self.assertEqual(len(hook[lang]["options"]), 3)
                self.assertIn(hook["lie"], (1, 2, 3))
            for name in {name for names in MEME_VARIANTS.values() for name in names}:
                self.assertTrue((MEMES / f"{name}_{lang}.jpg").is_file(), name)

    def test_old_database_gets_a_language_column(self):
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / "old.db")
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE users(uid TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
                        "consent INTEGER NOT NULL DEFAULT 0, interests TEXT NOT NULL DEFAULT '')")
            con.execute("INSERT INTO users VALUES('u', 'x', 1, 'tech')")
            con.commit()
            con.close()
            for _ in range(2):
                db = DB(path, "s")
                self.assertEqual((db.user("u")["lang"], db.interests("u")), ("en", ["tech"]))
                db.con.close()


class AITest(unittest.IsolatedAsyncioTestCase):
    def test_unpack(self):
        self.assertEqual(unpack("**Hi**\n[[a | b|]]\n((win))"), ("Hi", ["a", "b"], "win"))
        self.assertEqual(unpack("Hi (really)"), ("Hi (really)", [], None))
        self.assertEqual(unpack("Hi\n[[a | b"), ("Hi", ["a", "b"], None))

    def test_trim_keeps_roles_alternating(self):
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(61)]
        roles = [m["role"] for m in trim(history)]
        self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])))
        self.assertEqual((roles[0], roles[-1]), ("user", "user"))

    async def test_next_model_after_failure(self):
        client, tried = AI("gemini", "k", ["a", "b"]), []

        async def ask(model, system, messages):
            tried.append(model)
            if model == "a":
                raise AIError("503")
            return "ok"

        client._ask_gemini = ask
        with self.assertLogs(ai_module.log, "WARNING"):
            text, _ = await client.reply("s", [{"role": "user", "content": "hi"}])
        self.assertEqual((text, tried), ("ok", ["a", "b"]))


if __name__ == "__main__":
    unittest.main()
