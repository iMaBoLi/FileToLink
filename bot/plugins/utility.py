from time import perf_counter

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.i18n import t

PLUGIN_NAME = "Utilities"
router = Router(name="utility")
_STARTED_AT = perf_counter()


@router.message(Command("ping"))
async def ping(message: Message):
    elapsed_ms = (perf_counter() - _STARTED_AT) * 1000
    await message.answer(t(message.from_user.id, "ping", ms=f"{elapsed_ms:.1f}"))


@router.message(Command("id"))
async def show_ids(message: Message):
    await message.answer(t(message.from_user.id, "ids", user_id=message.from_user.id, chat_id=message.chat.id))
