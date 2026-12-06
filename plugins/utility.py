from time import perf_counter

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from i18n import t

PLUGIN_NAME = "Utilities"
router = Router(name="utility")
_STARTED_AT = perf_counter()


@router.message(Command("ping"))
async def ping(message: Message):
    elapsed_ms = (perf_counter() - _STARTED_AT) * 1000
    await message.answer(t(message.from_user.id, "ping", ms=f"{elapsed_ms:.1f}"))


@router.message(Command("id"))
async def show_ids(message: Message):
    await message.answer(
        f"شناسه کاربر: {message.from_user.id}\n"
        f"شناسه گفتگو: {message.chat.id}"
    )
