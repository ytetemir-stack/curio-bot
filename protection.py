"""Flood protection and removal of personal details from messages."""
import re
import time
from collections import deque

from aiogram import BaseMiddleware

from texts import from_telegram, tr

HIDDEN = "[hidden]"
PERSONAL = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"  # email
    r"|(?<!\w)@[A-Za-z]\w{4,31}"  # Telegram username
    r"|(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)"  # bank card
    r"|(?<![\d+])\d{12}(?!\d)"  # IIN
    r"|(?<!\d)(?:\+\d|[78])(?:[\s()-]*\d){10}(?!\d)"  # phone
)


def hide_personal(text: str) -> str:
    return PERSONAL.sub(HIDDEN, text)


class FloodGuard(BaseMiddleware):
    """Ignores a person for a while after too many actions in a minute. Lives in memory only."""

    def __init__(self, per_minute: int = 25, pause: int = 300):
        self.per_minute, self.pause = per_minute, pause
        self.recent: dict[int, deque[float]] = {}
        self.muted: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = event.from_user
        if user is None:
            return None
        moment = time.monotonic()
        if len(self.recent) > 5000:
            self.recent = {k: v for k, v in self.recent.items() if moment - v[-1] < 60}
            self.muted = {k: v for k, v in self.muted.items() if v > moment}
        if self.muted.get(user.id, 0) > moment:
            return None
        actions = self.recent.setdefault(user.id, deque())
        actions.append(moment)
        while moment - actions[0] >= 60:
            actions.popleft()
        if len(actions) > self.per_minute:
            self.muted[user.id] = moment + self.pause
            actions.clear()
            actions.append(moment)
            row = data["service"].db.user(data["service"].db.uid(user.id))
            lang = row["lang"] if row else from_telegram(user.language_code)
            await data["service"].bot.send_message(user.id, tr(lang, "slow_down", minutes=self.pause // 60))
            return None
        return await handler(event, data)
