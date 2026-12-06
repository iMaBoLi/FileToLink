from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import get_base_url
from storage import create_short_link, get_owned_file

PLUGIN_NAME = "Free short links"
router = Router(name="shortlinks")


@router.callback_query(F.data.startswith("short:create:"))
async def create_short(callback: CallbackQuery):
    token = callback.data.rsplit(":", 1)[1]
    record = get_owned_file(token, callback.from_user.id)
    base = get_base_url()
    if not record or not base:
        await callback.answer("فایل یا دامنه عمومی در دسترس نیست.", show_alert=True)
        return
    slug = create_short_link(token)
    await callback.message.answer(f"🔗 لینک کوتاه رایگان:\n{base}/s/{slug}\n\nاین لینک هم‌زمان با فایل منقضی می‌شود.")
    await callback.answer("لینک کوتاه ساخته شد.")
