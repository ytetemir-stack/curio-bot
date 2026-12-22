"""Settings, read from the environment or .env."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODELS = {
    # The lite model answers in about 2 seconds; the others cover for it when it is overloaded.
    "gemini": ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"],
    "claude": ["claude-haiku-5-5"],
}
KEY_NAMES = {"gemini": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY"}


@dataclass(frozen=True)
class Config:
    bot_token: str
    uid_salt: str
    admin_ids: frozenset[int]
    provider: str
    api_key: str
    models: list[str]
    db_path: str
    idle_minutes: float = 20
    daily_limit: int = 200
    total_limit: int = 1000
    invite_code: str = ""
    digest_hour: int = 21
    streaks: bool = True
    remind_hour: int = 19
    memes: bool = True


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def load() -> Config:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).with_name(".env"))

    def env(name: str, default: str = "") -> str:
        return os.getenv(name, "").strip() or default

    provider = env("AI_PROVIDER", "gemini").lower()
    if provider not in KEY_NAMES:
        raise SystemExit("AI_PROVIDER must be gemini or claude")
    missing = [n for n in ("BOT_TOKEN", "UID_SALT", KEY_NAMES[provider]) if not env(n)]
    if missing:
        raise SystemExit("Fill these in .env first: " + ", ".join(missing))
    try:
        admin_ids = frozenset(int(x) for x in _split(env("ADMIN_IDS")))
    except ValueError:
        raise SystemExit("ADMIN_IDS must be numbers separated by commas") from None

    invite_code = env("INVITE_CODE")
    if not re.fullmatch(r"[A-Za-z0-9_-]{0,32}", invite_code):
        raise SystemExit("INVITE_CODE: up to 32 Latin letters, digits, _ or -")

    return Config(
        bot_token=env("BOT_TOKEN"),
        uid_salt=env("UID_SALT"),
        admin_ids=admin_ids,
        provider=provider,
        api_key=env(KEY_NAMES[provider]),
        models=_split(env("AI_MODELS")) or DEFAULT_MODELS[provider],
        db_path=env("DB_PATH", "curio.db"),
        idle_minutes=float(env("IDLE_MINUTES", "20")),
        daily_limit=int(env("DAILY_MESSAGE_LIMIT", "200")),
        total_limit=int(env("TOTAL_DAILY_LIMIT", "1000")),
        invite_code=invite_code,
        digest_hour=int(env("DIGEST_HOUR", "21")),
        remind_hour=int(env("REMIND_HOUR", "19")),
        memes=env("MEMES", "on").lower() != "off",
        streaks=env("STREAKS", "on").lower() != "off",
    )
