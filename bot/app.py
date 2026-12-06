import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
import uvicorn

from bot.config import BOT_TOKEN, HOST, PORT, STORAGE_DIR, TELEGRAM_API_BASE
from bot.plugins import load_plugins
from bot.storage import delete_file, initialize_storage, list_expired_files
from bot.web import web
from bot.backup import backup_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def cleanup_expired_files():
    while True:
        try:
            for token in list_expired_files():
                delete_file(token)
        except Exception:
            logging.getLogger("filetolink.cleanup").exception("Expired-file cleanup failed")
        await asyncio.sleep(60)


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
    cleanup_task = asyncio.create_task(cleanup_expired_files())
    backup_task = asyncio.create_task(backup_loop(logging.getLogger('filetolink.backup')))
    dp = Dispatcher()
    # The bot is private-chat only: ignore all group/supergroup/channel messages and callbacks.
    dp.message.filter(F.chat.type == "private")
    dp.callback_query.filter(F.message.chat.type == "private")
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
        cleanup_task.cancel()
        backup_task.cancel()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
