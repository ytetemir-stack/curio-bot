"""CURIO: run with `python bot.py`."""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

import config
from ai import AI
from db import DB
from handlers import Service, router
from locales import DEFAULT, TEXTS
from protection import FloodGuard


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    settings = config.load()
    db = DB(settings.db_path, settings.uid_salt)
    ai = AI(settings.provider, settings.api_key, settings.models)
    async with Bot(settings.bot_token) as bot:
        service = Service(bot, db, ai, settings)
        dispatcher = Dispatcher(service=service)
        guard = FloodGuard()
        dispatcher.message.outer_middleware(guard)
        dispatcher.callback_query.outer_middleware(guard)
        dispatcher.include_router(router)
        for lang, texts in TEXTS.items():
            commands = [
                BotCommand(command=c, description=d) for c, d in texts["commands"].items()
                if c not in ("challenge", "me", "remind") or settings.streaks
            ]
            await bot.set_my_commands(commands, language_code=None if lang == DEFAULT else lang)
        logging.info("CURIO started, AI provider: %s, models: %s", settings.provider, ", ".join(settings.models))
        idle = asyncio.create_task(service.idle_loop())
        try:
            await dispatcher.start_polling(bot)
        finally:
            idle.cancel()
            await ai.close()


if __name__ == "__main__":
    asyncio.run(main())
