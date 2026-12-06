from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

from config import MAX_FILE_SIZE_MB
from storage import get_setting

PLUGIN_NAME = "Core commands"
router = Router(name="core")


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 ارسال فایل", callback_data="menu:upload"), InlineKeyboardButton(text="📁 فایل‌های من", callback_data="menu:files")],
        [InlineKeyboardButton(text="📊 آمار من", callback_data="menu:stats"), InlineKeyboardButton(text="🔐 خرید اشتراک", callback_data="menu:subscribe")],
        [InlineKeyboardButton(text="🧰 ابزارها", callback_data="menu:tools"), InlineKeyboardButton(text="❓ راهنما", callback_data="menu:help")],
        [InlineKeyboardButton(text="🛠 پنل مدیریت", callback_data="admin:open")]
    ])


@router.message(CommandStart())
async def start(message: Message):
    # Remove legacy persistent reply keyboards left by older bot versions.
    await message.answer("⌨️ منوی قدیمی حذف شد.", reply_markup=ReplyKeyboardRemove())
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    await message.answer(
        "✨ سلام! به FileToLink خوش اومدی. 👋\n\n"
        "هر فایل، عکس، ویدئو یا صوتی بفرستی، لینک دانلود مستقیم می‌گیری.\n"
        f"سقف تنظیم‌شده: {max_size_mb} مگابایت\n\n"
        "از دکمه‌های زیر برای مدیریت فایل‌ها و ابزارها استفاده کن.",
        reply_markup=main_menu()
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "راهنمای FileToLink\n\n"
        "۱) فایل یا رسانه را برای ربات بفرست.\n"
        "۲) لینک دانلود مستقیم دریافت می‌کنی.\n"
        "۳) از منوی فایل‌های من برای ساخت ZIP و مدیریت فایل‌ها استفاده کن.\n"
        "۴) برای راه‌اندازی دوباره منو /start را بزن.\n\n"
        "هرکس لینک را داشته باشد می‌تواند فایل را دانلود کند."
    )


@router.message(Command("plugins"))
async def plugins_command(message: Message):
    from plugins import LOADED_PLUGINS
    names = "\n".join(f"• {name}" for name in LOADED_PLUGINS) or "هیچ پلاگینی فعال نیست."
    await message.answer(f"پلاگین‌های فعال:\n{names}")
