import asyncio
import logging

from aiogram import Bot, Dispatcher
import uvicorn

from config import BOT_TOKEN, HOST, PORT
from handlers import router
from storage import initialize_storage
from web import web

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is required")

    initialize_storage()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    server = uvicorn.Server(
        uvicorn.Config(web, host=HOST, port=PORT, log_level="info")
    )
    try:
        await asyncio.gather(server.serve(), dp.start_polling(bot))
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
