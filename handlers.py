"""Telegram handlers and live sessions."""
import asyncio
import hmac
import json
import logging
import random
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, Message
from aiogram.utils.chat_action import ChatActionSender

import locales
import texts as t
from ai import AI, LANGUAGE, AIError, system_prompt, unpack
from config import Config
from db import DB, now
from protection import hide_personal
from texts import tr

log = logging.getLogger("curio")
router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

SUSTAINABLE_SHARE = 0.5  # half and half gives the fairest comparison of ratings
HOOK_ROUNDS = 3  # warm-up questions before the bot moves on to activities
MEME_GAP = 3  # AI messages between two memes
MAX_INPUT = 1000
MAX_UNANSWERED = 3  # reminders in a row without a visit before the bot gives up
BADGES = {
    "first": lambda p: p["sessions"] >= 1,
    "sessions10": lambda p: p["sessions"] >= 10,
    "streak3": lambda p: p["best"] >= 3,
    "streak7": lambda p: p["best"] >= 7,
    "challenges5": lambda p: p["challenges"] >= 5,
    "moods5": lambda p: p["moods"] >= 5,
}
CHALLENGES = json.loads(Path(__file__).with_name("challenges.json").read_text(encoding="utf-8"))
HOOKS = json.loads(Path(__file__).with_name("hooks.json").read_text(encoding="utf-8"))
MEMES = Path(__file__).with_name("memes")
MEME_VARIANTS = {"win": ("win1", "win2"), "fail": ("fail1", "fail2"), "wow": ("wow",),
                 "hi": ("hi",), "bored": ("bored",), "bye": ("bye",)}
CAPTION_LIMIT = 1024
STASH = json.loads(Path(__file__).with_name("fallback.json").read_text(encoding="utf-8"))


@dataclass
class Session:
    id: int
    uid: str
    chat_id: int
    lang: str
    context: dict  # interests, mood, sustainable
    history: list[dict] = field(default_factory=list)
    messages: int = 0
    last_seen: float = field(default_factory=time.monotonic)
    keyboard_message: int | None = None
    text: str = ""  # the last message, and whether it is a picture with a caption
    is_photo: bool = False
    options: list[str] = field(default_factory=list)
    since_meme: int = MEME_GAP
    offline_answer: str | None = None
    language_changed: bool = False
    stash: list[dict] = field(default_factory=list)

    @property
    def system(self) -> str:
        return system_prompt(**self.context, lang=self.lang)


class Service:
    """Live conversations. They stay in memory because message texts are never stored."""

    def __init__(self, bot: Bot, db: DB, ai: AI, config: Config):
        self.bot, self.db, self.ai, self.config = bot, db, ai, config
        self.live: dict[str, Session] = {}
        # One lock per person keeps fast double taps and messages in order.
        self.locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.file_ids: dict[str, str] = {}  # memes Telegram already has

    def lang(self, event: Message | CallbackQuery) -> str:
        user = self.db.user(self.db.uid(event.from_user.id))
        return user["lang"] if user else t.from_telegram(event.from_user.language_code)

    def limit_reached(self, uid: str) -> str | None:
        """The key of the text to show when no more replies are available today."""
        if self.db.all_replies_today() >= self.config.total_limit:
            return "limit_all"
        return "limit" if self.db.replies_today(uid) >= self.config.daily_limit else None

    def may_join(self, telegram_id: int, code: str) -> bool:
        return not self.config.invite_code or hmac.compare_digest(code.encode(), self.config.invite_code.encode()) or telegram_id in self.config.admin_ids

    def admin_uids(self) -> set[str]:
        return {self.db.uid(i) for i in self.config.admin_ids}

    async def tell_admins(self, key: str, **values) -> None:
        for admin in self.config.admin_ids:
            user = self.db.user(self.db.uid(admin))
            try:
                await self.bot.send_message(admin, tr(user["lang"] if user else locales.DEFAULT, key, **values))
            except TelegramAPIError as error:  # for example, this admin never opened the bot
                log.info("admin message not delivered: %s", error)

    def new_badges(self, uid: str, progress: dict) -> list[str]:
        return [badge for badge, earned in BADGES.items() if earned(progress) and self.db.award(uid, badge)]

    async def send_reminders(self) -> None:
        # The upper bound keeps a late restart from writing to people at night.
        hour = int(now()[11:13])
        if not self.config.streaks or not self.config.remind_hour <= hour < min(self.config.remind_hour + 3, 24):
            return
        for uid, chat_id, unanswered in self.db.reminders_due():
            lang, days = self.db.user(uid)["lang"], self.db.progress(uid)["streak"]
            last = unanswered > MAX_UNANSWERED
            text = tr(lang, "reminder_last") if last else (
                tr(lang, "reminder_streak", days=days) if days >= 2 else tr(lang, "reminder"))
            try:
                await self.bot.send_message(chat_id, text, reply_markup=None if last else t.challenge_kb(lang))
            except TelegramForbiddenError:
                last = True  # the person blocked the bot
            except TelegramAPIError as error:
                log.info("reminder not delivered: %s", error)
            if last:
                self.db.set_reminder(uid, None)
            await asyncio.sleep(0.05)  # stay under Telegram's rate limit

    async def send_digest(self) -> None:
        if not self.db.digest_due(self.config.digest_hour):
            return
        today = self.db.today(self.admin_uids())
        today["rating"] = "–" if today["rating"] is None else f"{today['rating']:.1f}"
        await self.tell_admins("digest", limit=self.config.total_limit, **today)

    async def send(self, chat_id: int, text: str, keyboard=None, meme: str | None = None, lang: str = "") -> Message:
        """Send a message, as a caption under a meme when one is given. The text arrives even if the picture fails."""
        if meme in MEME_VARIANTS and self.config.memes and len(text) <= CAPTION_LIMIT:
            name = f"{random.choice(MEME_VARIANTS[meme])}_{lang}"
            photo = self.file_ids.get(name) or FSInputFile(MEMES / f"{name}.jpg")
            try:
                sent = await self.bot.send_photo(chat_id, photo, caption=text, reply_markup=keyboard)
                if sent.photo:
                    self.file_ids[name] = sent.photo[-1].file_id
                return sent
            except TelegramForbiddenError:
                raise
            except (TelegramAPIError, OSError) as error:
                self.file_ids.pop(name, None)
                log.warning("meme %s not delivered: %s", name, error)
        return await self.bot.send_message(chat_id, text, reply_markup=keyboard)

    async def show_choice(self, chat_id: int, message_id: int, text: str, choice: str, is_photo: bool) -> None:
        """Replace the buttons with the answer, so the chat still reads as a conversation."""
        text = f"{text}\n\n👉 {choice}"
        try:
            if is_photo:
                await self.bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=text)
            else:
                await self.bot.edit_message_text(text, chat_id=chat_id, message_id=message_id)
        except TelegramAPIError:
            await self.drop_keyboard(chat_id, message_id)

    async def drop_keyboard(self, chat_id: int, message_id: int | None) -> None:
        if message_id is None:
            return
        try:
            await self.bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
        except TelegramAPIError:
            pass  # already removed, or the message is gone

    async def start(self, uid: str, chat_id: int, opening: str, mood: str | None = None) -> Session:
        await self.end(uid, "new_session")
        sustainable = random.random() < SUSTAINABLE_SHARE
        sid = self.db.start_session(uid, mood, None, sustainable)
        context = {
            "interests": self.db.interests(uid), "mood": t.MOODS.get(mood), "sustainable": sustainable,
        }
        session = self.live[uid] = Session(sid, uid, chat_id, self.db.user(uid)["lang"], context)
        session.history.append({"role": "user", "content": opening})
        return session

    async def end(self, uid: str, reason: str) -> Session | None:
        session = self.live.pop(uid, None)
        if session:
            self.db.end_session(uid, session.id, reason)
            await self.drop_keyboard(session.chat_id, session.keyboard_message)
        return session

    async def answer(self, session: Session) -> None:
        """Generate and send the reply to the last message in the history."""
        if session.language_changed:
            # The system prompt alone loses to a conversation already going in another language.
            session.history[-1]["content"] += (
                f"\n\n[The person has just switched the language. Reply in {LANGUAGE[session.lang]} from now on.]"
            )
            session.language_changed = False
        try:
            async with ChatActionSender.typing(chat_id=session.chat_id, bot=self.bot):
                text, ms = await self.ai.reply(session.system, session.history)
            self.db.event(session.uid, "ai_ok", session.id, ms)
            session.offline_answer = None
        except AIError:
            self.db.event(session.uid, "ai_fail", session.id)
            text = self.from_stash(session)
        if self.db.count_reply() == self.config.total_limit:
            await self.tell_admins("limit_alert", limit=self.config.total_limit)
        session.history.append({"role": "assistant", "content": text})
        text, session.options, meme = unpack(text)
        session.text = text[:4000] or "👇"
        session.since_meme += 1
        if session.since_meme <= MEME_GAP or meme not in ("win", "fail", "wow"):
            meme = None
        await self.drop_keyboard(session.chat_id, session.keyboard_message)
        session.keyboard_message = None
        keyboard = t.session_kb(session.lang, session.id, session.options, len(session.history))
        sent = await self.send(session.chat_id, session.text, keyboard, meme, session.lang)
        if meme:
            session.since_meme = 0
        session.is_photo = bool(sent.photo)
        session.keyboard_message = sent.message_id
        session.last_seen = time.monotonic()

    @staticmethod
    def from_stash(session: Session) -> str:
        intro = tr(session.lang, "offline_answer", answer=session.offline_answer) if session.offline_answer else ""
        if not session.stash:
            items = STASH[session.lang]
            session.stash = random.sample(items, len(items))
        item = session.stash.pop()
        session.offline_answer = item["answer"]
        return intro + tr(session.lang, "offline", question=item["question"])

    async def close_idle(self) -> None:
        limit = self.config.idle_minutes * 60
        for uid, session in list(self.live.items()):
            if time.monotonic() - session.last_seen < limit or self.locks[uid].locked():
                continue
            async with self.locks[uid]:
                if self.live.get(uid) is not session:
                    continue
                await self.end(uid, "idle")
                if session.messages:
                    try:
                        await self.bot.send_message(
                            session.chat_id, tr(session.lang, "rate_idle"), reply_markup=t.rating_kb(session.id)
                        )
                    except TelegramAPIError as error:  # for example, the person blocked the bot
                        log.info("idle message not delivered: %s", error)

    async def idle_loop(self) -> None:
        while True:
            await asyncio.sleep(30)
            try:
                await self.close_idle()
                self.db.daily_backup()
                await self.send_digest()
                await self.send_reminders()
            except Exception:
                log.exception("background check failed")


def _uid(service: Service, event: Message | CallbackQuery) -> str:
    return service.db.uid(event.from_user.id)


async def edit_text(call: CallbackQuery, text: str, keyboard=None) -> None:
    """Edit the tapped message by ID: Telegram sends no editable message object for old ones."""
    try:
        await call.bot.edit_message_text(
            text=text, chat_id=call.from_user.id, message_id=call.message.message_id, reply_markup=keyboard
        )
    except TelegramAPIError:
        await call.message.answer(text, reply_markup=keyboard)


async def ask_consent(message: Message, service: Service, lang: str, person: int, code: str = "",
                      meme: str | None = None) -> None:
    if not service.may_join(person, code):
        await message.answer(tr(lang, "invite_only"))
        return
    provider = locales.TEXTS[lang]["providers"][service.config.provider]
    await service.send(person, tr(lang, "consent", provider=provider), t.consent_kb(lang, code), meme, lang)


async def ask_mood(chat_id: int, service: Service, lang: str) -> None:
    meme = "bored" if random.random() < 0.4 else None  # not every time, or the joke gets old
    await service.send(chat_id, tr(lang, "pick_mood"), t.mood_kb(lang, service.config.streaks), meme, lang)


async def send_hook(chat_id: int, service: Service, lang: str, number: int, turn: int) -> None:
    await service.send(chat_id, hook_text(lang, number), t.hook_kb(number, turn))


def hook_text(lang: str, number: int) -> str:
    options = "\n".join(f"{n}. {text}" for n, text in enumerate(HOOKS[number][lang]["options"], 1))
    return tr(lang, "hook", options=options)


# --- commands ---

@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, service: Service):
    lang, code = service.lang(message), command.args or ""
    if service.db.has_consent(_uid(service, message)):
        await message.answer("👋", reply_markup=t.menu(lang))  # brings the button back after a cleared chat
        await ask_mood(message.chat.id, service, lang)
    elif not service.may_join(message.from_user.id, code):
        await message.answer(tr(lang, "invite_only"))
    else:
        # The code travels in the buttons: nothing is saved before consent.
        code = code if code == service.config.invite_code else ""
        await ask_consent(message, service, lang, message.from_user.id, code, "hi")


@router.message(Command("language"))
async def cmd_language(message: Message):
    await message.answer(locales.CHOOSE, reply_markup=t.language_kb())


@router.message(Command("help"))
async def cmd_help(message: Message, service: Service):
    await message.answer(tr(service.lang(message), "help", idle=f"{service.config.idle_minutes:g}"))


@router.message(Command("myid"))
async def cmd_myid(message: Message, service: Service):
    await message.answer(tr(service.lang(message), "my_id", id=message.from_user.id))


@router.message(Command("interests"))
async def cmd_interests(message: Message, service: Service):
    uid, lang = _uid(service, message), service.lang(message)
    if not service.db.has_consent(uid):
        return await ask_consent(message, service, lang, message.from_user.id)
    await message.answer(
        tr(lang, "pick_interests"), reply_markup=t.interests_kb(lang, service.db.interests(uid))
    )


@router.message(Command("delete"))
async def cmd_delete(message: Message, service: Service):
    lang = service.lang(message)
    await message.answer(tr(lang, "delete_ask"), reply_markup=t.delete_kb(lang))


@router.message(Command("stats"))
async def cmd_stats(message: Message, command: CommandObject, service: Service):
    if message.from_user.id not in service.config.admin_ids:
        return
    everyone = (command.args or "").strip().lower() == "all"
    exclude = set() if everyone else service.admin_uids()
    await message.answer(t.stats_text(service.db.stats(exclude), everyone))


@router.message(Command("invite"))
async def cmd_invite(message: Message, service: Service):
    if message.from_user.id not in service.config.admin_ids:
        return
    link, code = f"https://t.me/{(await message.bot.me()).username}", service.config.invite_code
    note = "Only people with this link can join:" if code else "INVITE_CODE is not set, so anyone can join:"
    await message.answer(f"{note}\n{link}{'?start=' + code if code else ''}")


@router.message(Command("export"))
async def cmd_export(message: Message, service: Service):
    if message.from_user.id not in service.config.admin_ids:
        return
    for name, content in service.db.export().items():
        await message.answer_document(BufferedInputFile(content, name))


# --- onboarding ---

@router.callback_query(F.data.startswith("lang:"))
async def on_language(call: CallbackQuery, service: Service):
    await call.answer()
    uid, (_, lang, *rest) = _uid(service, call), call.data.split(":")
    if lang not in locales.LANGUAGES:
        return
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    if not service.db.has_consent(uid):
        # Nothing is saved before consent, so the choice travels in the consent buttons.
        return await ask_consent(call.message, service, lang, call.from_user.id, rest[0] if rest else "")
    service.db.set_language(uid, lang)
    service.db.event(uid, "language", value=lang)
    if session := service.live.get(uid):
        session.lang, session.language_changed = lang, True
        session.stash, session.offline_answer = [], None
    await call.message.answer(tr(lang, "language_set"), reply_markup=t.menu(lang))


@router.callback_query(F.data.startswith("consent:"))
async def on_consent(call: CallbackQuery, service: Service):
    await call.answer()
    uid = _uid(service, call)
    _, answer, *rest = call.data.split(":")
    lang = rest[0] if rest and rest[0] in locales.LANGUAGES else service.lang(call)
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    if answer == "no":
        if not service.db.has_consent(uid):
            await call.message.answer(tr(lang, "declined"))
        return
    if not service.db.has_consent(uid):
        if not service.may_join(call.from_user.id, rest[1] if len(rest) > 1 else ""):
            return await call.message.answer(tr(lang, "invite_only"))
        service.db.give_consent(uid, lang)
        service.db.event(uid, "consent", value=lang)
    lang = service.lang(call)
    await call.message.answer(tr(lang, "ready"), reply_markup=t.menu(lang))
    await send_hook(call.from_user.id, service, lang, random.randrange(len(HOOKS)), 1)


@router.callback_query(F.data.startswith("hook:"))
async def on_hook(call: CallbackQuery, service: Service):
    await call.answer()
    uid, lang = _uid(service, call), service.lang(call)
    number, turn, choice = (int(x) for x in call.data.split(":")[1:])
    if number >= len(HOOKS) or not service.db.has_consent(uid) or service.locks[uid].locked():
        return
    async with service.locks[uid]:
        hook = HOOKS[number]
        right = choice == hook["lie"]
        await service.show_choice(call.from_user.id, call.message.message_id, hook_text(lang, number), str(choice), False)
        service.db.event(uid, "hook", value="right" if right else "wrong")
        text = tr(lang, "hook_right" if right else "hook_wrong", lie=hook["lie"], why=hook[lang]["why"])
        meme = ("win" if right else "fail") if turn == 1 else None
        await service.send(call.from_user.id, text, t.hook_next_kb(lang, number, turn, turn >= HOOK_ROUNDS), meme, lang)


@router.callback_query(F.data.startswith("more:"))
async def on_more(call: CallbackQuery, service: Service):
    await call.answer()
    if not service.db.has_consent(_uid(service, call)):
        return
    number, turn = (int(x) for x in call.data.split(":")[1:])
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    await send_hook(call.from_user.id, service, service.lang(call), (number + 1) % len(HOOKS), turn + 1)


@router.callback_query(F.data == "interests")
async def on_interests(call: CallbackQuery, service: Service):
    await call.answer()
    uid, lang = _uid(service, call), service.lang(call)
    if service.db.has_consent(uid):
        await call.message.answer(
            tr(lang, "pick_interests"), reply_markup=t.interests_kb(lang, service.db.interests(uid))
        )


@router.callback_query(F.data.startswith("int:"))
async def on_interest(call: CallbackQuery, service: Service):
    await call.answer()
    uid, key = _uid(service, call), call.data.split(":")[1]
    if key not in t.INTERESTS or not service.db.has_consent(uid):
        return
    chosen = service.db.interests(uid)
    chosen.remove(key) if key in chosen else chosen.append(key)
    service.db.set_interests(uid, chosen)
    try:
        await call.bot.edit_message_reply_markup(
            chat_id=call.from_user.id, message_id=call.message.message_id, reply_markup=t.interests_kb(service.lang(call), chosen)
        )
    except TelegramAPIError:
        pass  # two fast taps can produce an identical keyboard


@router.callback_query(F.data == "int_done")
async def on_interests_done(call: CallbackQuery, service: Service):
    await call.answer()
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    lang = service.lang(call)
    await call.message.answer(tr(lang, "interests_saved"), reply_markup=t.menu(lang))
    if service.db.has_consent(uid := _uid(service, call)) and uid not in service.live:
        await ask_mood(call.from_user.id, service, lang)


@router.callback_query(F.data.startswith("del:"))
async def on_delete(call: CallbackQuery, service: Service):
    await call.answer()
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    if call.data != "del:yes":
        return
    uid, lang = _uid(service, call), service.lang(call)
    async with service.locks[uid]:
        await service.end(uid, "deleted")
        service.db.delete_user(uid)
    await call.message.answer(tr(lang, "deleted"))


# --- session ---

@router.message(F.text.in_(t.BORED))
async def on_bored(message: Message, service: Service):
    lang = service.lang(message)
    if not service.db.has_consent(_uid(service, message)):
        return await ask_consent(message, service, lang, message.from_user.id)
    await ask_mood(message.chat.id, service, lang)


@router.callback_query(F.data == "moods")
async def on_moods(call: CallbackQuery, service: Service):
    await call.answer()
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    if service.db.has_consent(_uid(service, call)):
        await ask_mood(call.from_user.id, service, service.lang(call))


@router.callback_query(F.data.startswith(("mood:", "time:")))  # "time:" is on buttons sent by older versions
async def on_mood(call: CallbackQuery, service: Service):
    await call.answer()
    uid, mood = _uid(service, call), call.data.split(":")[1]
    if mood == "any":
        mood = random.choice(list(t.MOODS))
    if mood not in t.MOODS:
        return
    if not service.db.has_consent(uid):
        return await ask_consent(call.message, service, service.lang(call), call.from_user.id)
    if service.locks[uid].locked():
        return  # a second tap while the first one is still being answered
    async with service.locks[uid]:
        await service.drop_keyboard(call.from_user.id, call.message.message_id)
        if limit := service.limit_reached(uid):
            return await call.message.answer(tr(service.lang(call), limit))
        await service.answer(
            await service.start(uid, call.from_user.id, "I'm bored. Offer me three options.", mood)
        )


@router.callback_query(F.data.startswith("pick:"))
async def on_pick(call: CallbackQuery, service: Service):
    """An answer button. It counts as a message, the same as typing the answer."""
    await call.answer()
    uid = _uid(service, call)
    sid, turn, index = (int(x) for x in call.data.split(":")[1:])
    if service.locks[uid].locked():
        return
    async with service.locks[uid]:
        session = service.live.get(uid)
        if not session or session.id != sid:
            await service.drop_keyboard(call.from_user.id, call.message.message_id)
            lang = service.lang(call)
            return await call.message.answer(tr(lang, "session_over"), reply_markup=t.menu(lang))
        if turn != len(session.history) or index >= len(session.options):
            return  # a button from an earlier message
        if limit := service.limit_reached(uid):
            return await call.message.answer(tr(session.lang, limit))
        choice = session.options[index]
        await service.show_choice(session.chat_id, call.message.message_id, session.text, choice, session.is_photo)
        session.keyboard_message = None
        session.history.append({"role": "user", "content": choice})
        session.messages += 1
        service.db.count_message(uid, sid)
        await service.answer(session)


async def start_challenge(event: Message | CallbackQuery, message: Message, service: Service) -> None:
    uid, lang = _uid(service, event), service.lang(event)
    if not service.config.streaks:
        return
    if not service.db.has_consent(uid):
        return await ask_consent(message, service, lang, event.from_user.id)
    if service.locks[uid].locked():
        return
    async with service.locks[uid]:
        if limit := service.limit_reached(uid):
            await message.answer(tr(lang, limit))
            return
        brief = CHALLENGES[date.fromisoformat(now()[:10]).toordinal() % len(CHALLENGES)]
        opening = f"Run today's challenge with me, no options to choose from. The challenge: {brief}"
        await service.answer(await service.start(uid, event.from_user.id, opening, "challenge"))


@router.message(Command("challenge"))
async def cmd_challenge(message: Message, service: Service):
    await start_challenge(message, message, service)


@router.callback_query(F.data == "challenge")
async def on_challenge(call: CallbackQuery, service: Service):
    await call.answer()
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    await start_challenge(call, call.message, service)


@router.callback_query(F.data.startswith("else:"))
async def on_something_else(call: CallbackQuery, service: Service):
    await call.answer()
    uid, sid = _uid(service, call), int(call.data.split(":")[1])
    if service.locks[uid].locked():
        return
    async with service.locks[uid]:
        session = service.live.get(uid)
        if not session or session.id != sid:
            await service.drop_keyboard(call.from_user.id, call.message.message_id)
            lang = service.lang(call)
            return await call.message.answer(tr(lang, "session_over"), reply_markup=t.menu(lang))
        if limit := service.limit_reached(uid):
            return await call.message.answer(tr(service.lang(call), limit))
        service.db.count_reroll(uid, sid)
        session.offline_answer = None
        session.history.append(
            {"role": "user", "content": "Something else, please. Offer three new options, different from before."}
        )
        await service.answer(session)


@router.callback_query(F.data.startswith("fin:"))
async def on_finish(call: CallbackQuery, service: Service):
    await call.answer()
    uid, sid = _uid(service, call), int(call.data.split(":")[1])
    async with service.locks[uid]:
        await service.drop_keyboard(call.from_user.id, call.message.message_id)
        session = service.live.get(uid)
        if session and session.id == sid:
            await service.end(uid, "finish")
            return await call.message.answer(tr(service.lang(call), "rate"), reply_markup=t.rating_kb(sid))
        # The bot restarted mid-session: it can still be rated once.
        row = service.db.session(sid, uid)
        if row and row["end_reason"] == "bot_restart" and row["rating"] is None:
            return await call.message.answer(tr(service.lang(call), "rate"), reply_markup=t.rating_kb(sid))


@router.callback_query(F.data.startswith("rate:"))
async def on_rate(call: CallbackQuery, service: Service):
    await call.answer()
    _, sid, rating = call.data.split(":")
    uid = _uid(service, call)
    row = service.db.session(int(sid), uid)
    if not row or row["rating"] is not None or rating not in "12345":
        return
    service.db.rate(uid, int(sid), int(rating))
    lang = service.lang(call)
    await edit_text(call, tr(lang, "rated", stars="⭐" * int(rating)))
    if int(rating) <= 3:
        await call.message.answer(tr(lang, "ask_reason"), reply_markup=t.reasons_kb(lang, int(sid)))
    else:
        await ask_last(call, service, lang, int(sid))


async def ask_last(call: CallbackQuery, service: Service, lang: str, sid: int) -> None:
    """One closing question: the first time whether they would come back, later whether it replaced scrolling."""
    if service.db.asked_would_return(_uid(service, call)):
        await call.message.answer(tr(lang, "ask_replaced"), reply_markup=t.replaced_kb(lang, sid))
    else:
        await call.message.answer(tr(lang, "ask_again"), reply_markup=t.again_kb(lang, sid))


@router.callback_query(F.data.startswith("why:"))
async def on_reason(call: CallbackQuery, service: Service):
    await call.answer()
    _, sid, reason = call.data.split(":")
    uid, lang = _uid(service, call), service.lang(call)
    row = service.db.session(int(sid), uid)
    if not row or row["low_reason"] is not None or reason not in t.REASONS:
        return
    service.db.set_low_reason(uid, int(sid), reason)
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    await ask_last(call, service, lang, int(sid))


@router.callback_query(F.data.startswith("repl:"))
async def on_replaced(call: CallbackQuery, service: Service):
    await call.answer()
    _, sid, answer = call.data.split(":")
    uid = _uid(service, call)
    row = service.db.session(int(sid), uid)
    if not row or row["replaced_scrolling"] is not None or answer not in t.REPLACED:
        return
    service.db.set_replaced(uid, int(sid), answer)
    await say_thanks(call, service, uid)


@router.callback_query(F.data.startswith("again:"))
async def on_again(call: CallbackQuery, service: Service):
    await call.answer()
    _, sid, answer = call.data.split(":")
    uid = _uid(service, call)
    row = service.db.session(int(sid), uid)
    if not row or answer not in t.AGAIN or service.db.asked_would_return(uid):
        return
    service.db.set_would_return(uid, int(sid), answer)
    await say_thanks(call, service, uid)


async def say_thanks(call: CallbackQuery, service: Service, uid: str) -> None:
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    lang = service.lang(call)
    text = tr(lang, "thanks")
    meme = "bye" if random.random() < 0.5 else None
    if not service.config.streaks:
        await service.send(call.from_user.id, text, t.menu(lang), meme, lang)
        return
    progress = service.db.progress(uid)
    days = progress["streak"]
    text += "\n\n" + (tr(lang, "streak", days=days) if days >= 2 else tr(lang, "streak_first"))
    if badges := service.new_badges(uid, progress):
        names = locales.TEXTS[lang]["badges"]
        text += "\n\n" + tr(lang, "new_badge", badges="\n".join(names[b] for b in badges))
    await service.send(call.from_user.id, text, t.menu(lang), meme, lang)
    if "first" in badges and not service.db.reminder_on(uid):  # offered once
        await call.message.answer(
            tr(lang, "remind_offer", hour=service.config.remind_hour), reply_markup=t.remind_kb(lang, False)
        )


@router.message(Command("me"))
async def cmd_me(message: Message, service: Service):
    uid, lang = _uid(service, message), service.lang(message)
    if not service.config.streaks:
        return
    if not service.db.has_consent(uid):
        return await ask_consent(message, service, lang, message.from_user.id)
    progress = service.db.progress(uid)
    service.new_badges(uid, progress)
    have = service.db.badges(uid)
    names = locales.TEXTS[lang]["badges"]
    lines = "\n".join(names[b] if b in have else "🔒 " + names[b].split(" ", 1)[1] for b in BADGES)
    await message.answer(tr(lang, "progress", badges=lines, have=len(have), all=len(BADGES), **progress))


@router.message(Command("remind"))
async def cmd_remind(message: Message, service: Service):
    uid, lang = _uid(service, message), service.lang(message)
    if not service.config.streaks:
        return
    if not service.db.has_consent(uid):
        return await ask_consent(message, service, lang, message.from_user.id)
    enabled = service.db.reminder_on(uid)
    await message.answer(
        tr(lang, "remind_status" if enabled else "remind_offer", hour=service.config.remind_hour),
        reply_markup=t.remind_kb(lang, enabled),
    )


@router.callback_query(F.data.startswith("remind:"))
async def on_remind(call: CallbackQuery, service: Service):
    await call.answer()
    uid, lang = _uid(service, call), service.lang(call)
    if not service.db.has_consent(uid):
        return
    await service.drop_keyboard(call.from_user.id, call.message.message_id)
    if call.data == "remind:on":
        service.db.set_reminder(uid, call.from_user.id)
        await call.message.answer(tr(lang, "remind_on_done", hour=service.config.remind_hour))
    else:
        service.db.set_reminder(uid, None)
        await call.message.answer(tr(lang, "remind_off_done"))


@router.message(F.text)
async def on_text(message: Message, service: Service):
    uid, lang = _uid(service, message), service.lang(message)
    if not service.db.has_consent(uid):
        return await ask_consent(message, service, lang, message.from_user.id)
    if message.text.startswith("/"):
        return await message.answer(tr(lang, "unknown_command"))
    if len(message.text) > MAX_INPUT:
        return await message.answer(tr(lang, "too_long"))
    text = hide_personal(message.text)
    async with service.locks[uid]:
        if not service.db.has_consent(uid):
            return  # data was deleted while this message waited
        if limit := service.limit_reached(uid):
            return await message.answer(tr(lang, limit))
        session = service.live.get(uid)
        if session:
            session.history.append({"role": "user", "content": text})
        else:
            session = await service.start(uid, message.chat.id, text)
        session.last_seen = time.monotonic()
        session.messages += 1
        service.db.count_message(uid, session.id)
        await service.answer(session)


@router.message()
async def on_other(message: Message, service: Service):
    await message.answer(tr(service.lang(message), "text_only"))
