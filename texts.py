"""Text lookup, keyboards and the admin report. The wording is in locales.py."""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from locales import DEFAULT, EN, LANGUAGES, TEXTS

# These are saved to the database and sent to the model, so they do not depend on the language.
INTERESTS = tuple(EN["interests"])
MOODS = {
    "learn": "wants to learn something new",
    "explore": "wants to explore places, cultures and the city from the chat",
    "create": "wants to create something",
    "relax": "wants to slow down and relax",
    "fun": "wants to have fun",
}
REPLACED = tuple(EN["replaced"])
AGAIN = tuple(EN["again"])
REASONS = tuple(EN["reasons"])
BORED = {texts["bored"] for texts in TEXTS.values()}


def tr(lang: str, key: str, **values) -> str:
    text = TEXTS[lang][key]
    return text.format(**values) if values else text


def from_telegram(code: str | None) -> str:
    """Best guess from the person's Telegram app language, until they choose."""
    code = (code or "").split("-")[0].lower()
    return code if code in LANGUAGES else DEFAULT


def menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=tr(lang, "bored"))]], resize_keyboard=True, is_persistent=True,
        input_field_placeholder=tr(lang, "placeholder"),
    )


def _inline(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows]
    )


def _pairs(items: list) -> list:
    return [items[i:i + 2] for i in range(0, len(items), 2)]


def language_kb(invite: str = ""):
    return _inline([(name, f"lang:{code}:{invite}") for code, name in LANGUAGES.items()])


def consent_kb(lang: str, invite: str = ""):
    return _inline([
        (tr(lang, "yes_in"), f"consent:yes:{lang}:{invite}"), (tr(lang, "no_thanks"), f"consent:no:{lang}")
    ], [(name, f"lang:{code}:{invite}") for code, name in LANGUAGES.items() if code != lang])


def hook_kb(number: int, turn: int):
    return _inline([(str(n), f"hook:{number}:{turn}:{n}") for n in (1, 2, 3)])


def hook_next_kb(lang: str, number: int, turn: int, last: bool):
    play = (tr(lang, "hook_play"), "moods")
    return _inline([play] if last else [(tr(lang, "hook_more"), f"more:{number}:{turn}"), play])


def interests_kb(lang: str, chosen: list[str]):
    labels = TEXTS[lang]["interests"]
    buttons = [(("✓ " if key in chosen else "") + labels[key], f"int:{key}") for key in INTERESTS]
    return _inline(*_pairs(buttons), [(tr(lang, "done"), "int_done")])


def mood_kb(lang: str, challenge: bool):
    moods = [(TEXTS[lang]["moods"][key], f"mood:{key}") for key in MOODS]
    rows = _pairs([*moods, (tr(lang, "surprise"), "mood:any")])
    if challenge:
        rows.append([(tr(lang, "challenge"), "challenge")])
    return _inline(*rows, [(tr(lang, "my_interests"), "interests")])


def session_kb(lang: str, sid: int, options: list[str] = (), turn: int = 0):
    """Answer buttons for this message, then the two that are always there."""
    answers = [(text[:60], f"pick:{sid}:{turn}:{i}") for i, text in enumerate(options)]
    short = len(answers) <= 4 and sum(len(text) for text, _ in answers) <= 24
    rows = [answers] if answers and short else [[answer] for answer in answers]
    return _inline(*rows, [(tr(lang, "else"), f"else:{sid}"), (tr(lang, "finish"), f"fin:{sid}")])


def rating_kb(sid: int):
    return _inline([(str(n), f"rate:{sid}:{n}") for n in range(1, 6)])


def replaced_kb(lang: str, sid: int):
    return _inline([(TEXTS[lang]["replaced"][key], f"repl:{sid}:{key}") for key in REPLACED])


def again_kb(lang: str, sid: int):
    return _inline([(TEXTS[lang]["again"][key], f"again:{sid}:{key}") for key in AGAIN])


def reasons_kb(lang: str, sid: int):
    return _inline(*_pairs([(TEXTS[lang]["reasons"][key], f"why:{sid}:{key}") for key in REASONS]))


def delete_kb(lang: str):
    return _inline([(tr(lang, "delete_yes"), "del:yes"), (tr(lang, "delete_no"), "del:no")])


def remind_kb(lang: str, enabled: bool):
    return _inline([(tr(lang, "remind_off"), "remind:off") if enabled else (tr(lang, "remind_yes"), "remind:on")])


def challenge_kb(lang: str):
    return _inline([(tr(lang, "challenge"), "challenge")], [(tr(lang, "remind_off"), "remind:off")])


def _verdict(part: int, whole: int, success: int, iterate: int) -> str:
    if not whole:
        return "no data yet"
    percent = 100 * part / whole
    label = "✅ success" if percent >= success else "⚠️ iterate" if percent >= iterate else "❌ rethink"
    return f"{percent:.0f}% ({part}/{whole}) {label}"


def stats_text(s: dict, everyone: bool) -> str:
    def num(value, suffix=""):
        return "–" if value is None else f"{value:.1f}{suffix}"

    calls = s["ai_ok"] + s["ai_fail"]
    return "\n".join([
        "📊 CURIO pilot" + (" (admins included)" if everyone else " (admins excluded, /stats all to include)"),
        "",
        f"Participants: {s['users']}",
        f"Finished sessions: {s['ended']}",
        "",
        f"Usefulness, rated 4–5 (goal 70%): {_verdict(s['useful'], s['rated'], 70, 50)}",
        f"Engagement, 3+ messages (goal 60%): {_verdict(s['engaged'], s['ended'], 60, 40)}",
        f"Return, 3+ active days (goal 50%): {_verdict(s['returned'], s['users'], 50, 30)}",
        "",
        f"Tried an activity: {s['tried']} people (goal 20)",
        f"Would use CURIO again: {s['again_yes']}/{s['again_answered']} said yes",
        f"Replaced scrolling: {s['replaced']}/{s['answered']} said yes",
        "Why rated 1–3: " + (", ".join(f"{EN['reasons'].get(k, k)} {n}" for k, n in s["reasons"]) or "–"),
        f"Average rating: {num(s['avg_rating'])}",
        f"Rating, sustainable vs regular: {num(s['eco_rating'])} vs {num(s['regular_rating'])}",
        f"Average session: {num(s['avg_messages'])} messages, {num(s['avg_minutes'], ' min')}",
        f"AI failures: {s['ai_fail']}/{calls}, average reply {num(s['ai_ms'] and s['ai_ms'] / 1000, ' s')}",
    ])
