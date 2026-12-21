import sqlite3
import sys
import time
import unittest
from datetime import datetime
from pathlib import Path
from string import Formatter
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat, Message, Update

import ai as ai_module
from ai import AI, AIError, trim
from config import Config
from db import DB
from locales import TEXTS
from handlers import STASH, Service, router

ADMIN, USER = 1, 42


class FakeTelegram(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls, self.next_id = [], 1000

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if type(method).__name__ in ("SendMessage", "SendDocument"):
            self.next_id += 1
            return Message(message_id=self.next_id, date=datetime.now(), chat=Chat(id=method.chat_id, type="private"))
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


class FakeAI:
    def __init__(self):
        self.fail, self.seen = False, []

    async def reply(self, system, history):
        self.seen.append((system, [dict(m) for m in history]))
        if self.fail:
            raise AIError("down")
        return "A) x B) y C) z", 1500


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
        return [m.text for m in self.tg.calls if type(m).__name__ == "SendMessage"]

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
        self.assertIn("take part", self.sent()[-1])

    async def test_full_session(self):
        await self.join()
        await self.say("😴 I'm bored")
        await self.tap("mood:learn")
        await self.tap("time:learn:10")
        self.assertIn("science", self.ai.seen[0][0])
        for text in ("A", "42", "why?"):
            await self.say(text)
        await self.tap("else:1")
        await self.tap("fin:1")
        await self.tap("fin:1")
        await self.tap("rate:1:5")
        await self.tap("rate:1:1")
        await self.tap("repl:1:yes")
        row = self.db.session(1, self.uid)
        self.assertEqual((row["messages"], row["rerolls"], row["rating"], row["replaced_scrolling"], row["end_reason"]),
                         (3, 1, 5, "yes", "finish"))
        self.assertEqual(sum("How worthwhile" in x for x in self.sent()), 1)
        roles = [m["role"] for m in self.ai.seen[-1][1]]
        self.assertEqual(roles, ["user", "assistant"] * 4 + ["user"])
        dump = "\n".join(self.db.con.iterdump())
        self.assertNotIn("why?", dump)
        self.assertNotIn("'42'", dump)

    async def test_whole_flow_in_each_language(self):
        for user, lang in ((101, "ru"), (102, "kk")):
            texts = TEXTS[lang]
            await self.join(user, lang)
            self.assertEqual(self.sent()[-1], texts["ready"])
            await self.say(texts["bored"], user)
            self.assertEqual(self.sent()[-1], texts["pick_mood"])
            await self.tap("time:fun:10", user)
            self.assertIn({"ru": "Russian", "kk": "Kazakh"}[lang], self.ai.seen[-1][0])
            sid = self.service.live[self.db.uid(user)].id
            await self.tap(f"fin:{sid}", user)
            self.assertEqual(self.sent()[-1], texts["rate"])
            await self.tap(f"rate:{sid}:5", user)
            self.assertEqual(self.sent()[-1], texts["ask_replaced"])
            await self.tap(f"repl:{sid}:yes", user)
            self.assertEqual(self.sent()[-1], texts["thanks"])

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
        await self.tap("mood:fun")
        await self.tap("time:fun:30")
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
        self.assertEqual(sum("got busy" in x for x in self.sent()), 1)

    async def test_delete_erases_everything(self):
        await self.join()
        await self.say("hi")
        await self.tap("del:yes")
        for table in ("users", "sessions", "events"):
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
        with patch.object(self.service, "over_limit", return_value=True):
            await self.say("hi")
        self.assertEqual(self.ai.seen, [])

    async def test_return_metric_counts_days(self):
        self.db.give_consent("u")
        for day in ("01", "02", "03"):
            self.db.con.execute("INSERT INTO events(ts,uid,type) VALUES(?,?,?)",
                                (f"2026-12-{day}T10:00:00+05:00", "u", "session_start"))
        self.assertEqual(self.db.stats()["returned"], 1)
        self.assertEqual(self.db.stats({"u"})["returned"], 0)


class LocaleTest(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        def shape(value):
            if isinstance(value, dict):
                return {k: shape(v) for k, v in value.items()}
            return sorted(field for _, field, _, _ in Formatter().parse(value) if field)

        for lang, texts in TEXTS.items():
            self.assertEqual(shape(texts), shape(TEXTS["en"]), lang)
            self.assertTrue(STASH[lang])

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
