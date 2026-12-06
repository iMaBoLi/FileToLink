from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import MAX_FILE_SIZE_MB
from storage import get_setting

PLUGIN_NAME = "Core commands"
router = Router(name="core")


@router.message(CommandStart())
async def start(message: Message):
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 ارسال فایل", callback_data="menu:upload"), InlineKeyboardButton(text="📁 فایل‌های من", callback_data="menu:files")],
        [InlineKeyboardButton(text="📊 آمار من", callback_data="menu:stats"), InlineKeyboardButton(text="🔐 خرید اشتراک", callback_data="menu:subscribe")],
        [InlineKeyboardButton(text="🧰 ابزارها", callback_data="menu:tools"), InlineKeyboardButton(text="❓ راهنما", callback_data="menu:help")],
        [InlineKeyboardButton(text="🛠 پنل مدیریت", callback_data="admin:open")]
    ])
    await message.answer(
        "✨ سلام! به FileToLink خوش اومدی. 👋\n\n"
        "هر فایل، عکس، ویدئو یا صوتی بفرستی، لینک دانلود مستقیم می‌گیری.\n\n"
        f"سقف تنظیم‌شده: {MAX_FILE_SIZE_MB} مگابایت (دریافت بالای ۲۰ مگ نیازمند Local Bot API است)\n\n"
        "دستورها:\n"
        "/myfiles - فهرست فایل‌های من\n"
        "/stats - آمار فایل‌های من\n"
        "/fileinfo TOKEN - جزئیات یک فایل\n"
        "/rename TOKEN نام_جدید - تغییر نام فایل\n"
        "/delete TOKEN - حذف فایل\n"
        "/plugins - فهرست پلاگین‌های فعال\n"
        "/help - راهنما"
    , reply_markup=keyboard)


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "راهنمای FileToLink\n\n"
        "۱) فایل یا رسانه را برای ربات بفرست.\n"
        "۲) لینک دانلود مستقیم دریافت می‌کنی.\n"
        "۳) با /myfiles فایل‌های اخیرت را ببین.\n"
        "۴) با /fileinfo TOKEN جزئیات فایل را ببین.\n"
        "۵) با /rename TOKEN نام فایل را تغییر بده.\n"
        "۶) با /delete TOKEN فایل را حذف کن.\n\n"
        "هرکس لینک را داشته باشد می‌تواند فایل را دانلود کند."
    )


@router.message(Command("plugins"))
async def plugins_command(message: Message):
    from plugins import LOADED_PLUGINS

    names = "\n".join(f"• {name}" for name in LOADED_PLUGINS) or "هیچ پلاگینی فعال نیست."
    await message.answer(f"پلاگین‌های فعال:\n{names}")
