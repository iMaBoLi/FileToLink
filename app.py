import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
import uvicorn

from config import BOT_TOKEN, HOST, PORT, STORAGE_DIR, TELEGRAM_API_BASE
from plugins import load_plugins
from storage import initialize_storage
from web import web

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is required")

    # Creates the file-storage directory and initializes SQLite or PostgreSQL automatically.
    initialize_storage()

    if TELEGRAM_API_BASE:
        migration_marker = STORAGE_DIR / ".telegram_local_api_migrated"
        if not migration_marker.exists():
            logging.getLogger("filetolink").warning(
                "Migrating bot from Telegram cloud Bot API to Local Bot API"
            )
            cloud_bot = Bot(BOT_TOKEN)
            try:
                await cloud_bot.log_out()
            finally:
                await cloud_bot.session.close()
            migration_marker.write_text("completed", encoding="utf-8")

        session = AiohttpSession(
            api=TelegramAPIServer.from_base(TELEGRAM_API_BASE, is_local=True)
        )
        bot = Bot(BOT_TOKEN, session=session)
    else:
        bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    active_plugins = load_plugins(dp)
    logging.getLogger("filetolink").info(
        "Started with %d plugins: %s", len(active_plugins), ", ".join(active_plugins)
    )

    # Polling and webhooks cannot be active at the same time.
    # Remove any previously configured webhook without discarding pending updates.
    await bot.delete_webhook()

    server = uvicorn.Server(
        uvicorn.Config(web, host=HOST, port=PORT, log_level="info")
    )
    try:
        await asyncio.gather(server.serve(), dp.start_polling(bot))
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
