from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import ADMIN_ID
from storage import create_subscription_request

PLUGIN_NAME = "Interactive menu"
router = Router(name="menu")


@router.callback_query(F.data == "menu:upload")
async def upload_hint(callback: CallbackQuery):
    await callback.message.answer("📎 فایل، عکس، ویدئو یا صوتت رو همین‌جا ارسال کن؛ بقیه کارها با من!")
    await callback.answer()


@router.callback_query(F.data == "menu:files")
async def files_hint(callback: CallbackQuery):
    await callback.message.answer("📁 برای دیدن فایل‌هات دستور /myfiles رو بزن.")
    await callback.answer()


@router.callback_query(F.data == "menu:stats")
async def stats_hint(callback: CallbackQuery):
    await callback.message.answer("📊 برای مشاهده آمار دقیق حسابت دستور /stats رو بزن.")
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def help_hint(callback: CallbackQuery):
    await callback.message.answer("📘 فایل رو ارسال کن تا لینک مستقیم بگیری. برای مدیریت فایل‌ها از /myfiles و /stats استفاده کن.")
    await callback.answer()


@router.callback_query(F.data == "menu:tools")
async def tools_hint(callback: CallbackQuery):
    await callback.message.answer("🧰 ابزارهای پردازش و فشرده‌سازی فایل در حال آماده‌سازی‌اند.")
    await callback.answer()


@router.callback_query(F.data == "menu:subscribe")
async def subscribe(callback: CallbackQuery):
    user = callback.from_user
    request_id = create_subscription_request(user.id, user.username or "", user.full_name or "")
    username = f"@{user.username}" if user.username else "ندارد"
    admin_text = (
        "🛎 درخواست خرید اشتراک جدید\n\n"
        f"🔖 درخواست: #{request_id}\n"
        f"👤 نام: {user.full_name}\n"
        f"🔗 نام کاربری: {username}\n"
        f"🆔 شناسه تلگرام: {user.id}"
    )
    admin_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ بررسی شد", callback_data=f"admin:req:{request_id}:reviewed"),
        InlineKeyboardButton(text="❌ رد درخواست", callback_data=f"admin:req:{request_id}:rejected")
    ]])
    try:
        await callback.bot.send_message(ADMIN_ID, admin_text, reply_markup=admin_keyboard)
        await callback.message.answer("✅ درخواستت برای ادمین ارسال شد. برای هماهنگی خرید اشتراک باهات تماس گرفته می‌شه.")
    except Exception:
        await callback.message.answer("⚠️ ارسال درخواست ممکن نشد. کمی بعد دوباره امتحان کن.")
    await callback.answer()
