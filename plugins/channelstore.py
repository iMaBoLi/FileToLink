import secrets

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from config import SUPPORT_CHANNEL_ID, STORAGE_DIR
from storage import get_channel_file, get_owned_file, save_channel_file

PLUGIN_NAME = "Support channel archive"
router = Router(name="channelstore")


@router.callback_query(F.data.startswith("channel:save:"))
async def save_to_channel(callback: CallbackQuery):
    if not SUPPORT_CHANNEL_ID:
        await callback.answer("شناسه کانال پشتیبانی در تنظیمات ربات ثبت نشده.", show_alert=True)
        return
    token = callback.data.rsplit(":", 1)[1]
    record = get_owned_file(token, callback.from_user.id)
    path = STORAGE_DIR / token
    if not record or not path.is_file():
        await callback.answer("فایل موقت منقضی شده یا پیدا نشد.", show_alert=True)
        return
    await callback.answer("در حال ارسال فایل به کانال...")
    try:
        channel_id = int(SUPPORT_CHANNEL_ID) if SUPPORT_CHANNEL_ID.lstrip("-").isdigit() else SUPPORT_CHANNEL_ID
        sent = await callback.bot.send_document(
            chat_id=channel_id,
            document=FSInputFile(path, filename=record["filename"]),
            caption=f"📦 آرشیو FileToLink\nنام: {record['filename']}\nشناسه کاربر: {callback.from_user.id}"
        )
        file_id = sent.document.file_id
        code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()
        save_channel_file(code, callback.from_user.id, record["filename"], file_id, sent.message_id)
        await callback.message.answer(
            f"✅ فایل در کانال پشتیبانی ذخیره شد.\n"
            f"🆔 شناسه دائمی: {code}\n"
            f"برای دریافت دوباره از دستور /getfile {code} استفاده کن."
        )
    except Exception:
        await callback.message.answer("❌ ذخیره در کانال ناموفق بود. بررسی کن ربات در کانال ادمین باشد و اجازه ارسال فایل داشته باشد.")


@router.message(Command("getfile"))
async def get_saved_file(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("فرمت: /getfile شناسه")
        return
    record = get_channel_file(parts[1].strip().upper(), message.from_user.id)
    if not record:
        await message.answer("فایلی با این شناسه در آرشیو حساب تو پیدا نشد.")
        return
    await message.answer_document(record["file_id"], caption=f"📦 {record['filename']}\n🆔 {parts[1].strip().upper()}")
