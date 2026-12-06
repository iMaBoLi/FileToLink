from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import ADMIN_ID
from storage import create_subscription_request, list_user_files, user_stats

PLUGIN_NAME = "Interactive menu"
router = Router(name="menu")


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


@router.callback_query(F.data == "menu:upload")
async def upload_hint(callback: CallbackQuery):
    await callback.message.answer("📎 همین‌جا فایل، عکس، ویدئو یا صوتت رو ارسال کن.")
    await callback.answer()


@router.callback_query(F.data == "menu:files")
async def files_hint(callback: CallbackQuery):
    rows = list_user_files(callback.from_user.id, 10)
    if not rows:
        await callback.message.answer("📁 هنوز فایلی آپلود نکردی.")
        await callback.answer()
        return
    buttons = []
    for item in rows:
        buttons.append([InlineKeyboardButton(
            text=f"➕ {item['filename'][:32]} · {format_size(item['size'])}",
            callback_data=f"zip:add:{item['token']}"
        ), InlineKeyboardButton(text="🗑 حذف", callback_data=f"file:delete:{item['token']}")])
    buttons.append([InlineKeyboardButton(text="🗜 ساخت ZIP از انتخاب‌ها", callback_data="zip:make"),
                    InlineKeyboardButton(text="🧹 پاک‌کردن انتخاب‌ها", callback_data="zip:clear")])
    await callback.message.answer(
        "📁 فایل‌های اخیرت\nبرای افزودن فایل به آرشیو ZIP روی آن بزن؛ می‌تونی چند فایل انتخاب کنی.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


@router.callback_query(F.data == "menu:stats")
async def stats_hint(callback: CallbackQuery):
    data = user_stats(callback.from_user.id)
    await callback.message.answer(
        "📊 آمار حساب تو\n\n"
        f"📁 تعداد فایل‌ها: {data['count']}\n"
        f"💾 حجم کل: {format_size(data['bytes']) if data['bytes'] else '0 KB'}\n"
        f"⬇️ تعداد دانلودها: {data['downloads']}"
    )
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def help_hint(callback: CallbackQuery):
    await callback.message.answer(
        "📘 راهنما\n\nفایل را ارسال کن تا لینک مستقیم بگیری.\n"
        "از «فایل‌های من» چند فایل را انتخاب کن و ZIP بساز.\n"
        "دکمه‌های هر فایل هم ابزارهای مرتبط را اجرا می‌کنند."
    )
    await callback.answer()


@router.callback_query(F.data == "menu:tools")
async def tools_hint(callback: CallbackQuery):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗜 ساخت ZIP از فایل‌ها", callback_data="menu:files")],
        [InlineKeyboardButton(text="📦 فشرده‌سازی فایل", callback_data="tools:compress_help")],
        [InlineKeyboardButton(text="🏠 منوی اصلی", callback_data="menu:home")]
    ])
    await callback.message.answer("🧰 ابزارها\n\nبرای ZIP چند فایل را از بخش فایل‌های من انتخاب کن. برای فشرده‌سازی اختصاصی، دکمه زیر فایل آپلودشده را بزن.", reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "tools:compress_help")
async def compress_help(callback: CallbackQuery):
    await callback.message.answer("📦 ابتدا فایل را ارسال کن؛ سپس دکمه «فشرده‌سازی فایل» زیر لینک آن را بزن.")
    await callback.answer()


@router.callback_query(F.data == "menu:channel")
async def channel_help(callback: CallbackQuery):
    await callback.message.answer("📣 آرشیو کانال پشتیبانی مستقل از لینک‌سازی است. زیر فایل آپلودشده «ذخیره در کانال پشتیبانی» را بزن؛ سپس با /getfile شناسه فایل را هر زمان خواستی دریافت کن.")
    await callback.answer()

@router.callback_query(F.data == "menu:short")
async def short_help(callback: CallbackQuery):
    await callback.message.answer("🔗 لینک کوتاه رایگان است. بعد از آپلود فایل، دکمه «لینک کوتاه رایگان» را بزن. لینک کوتاه تا زمان انقضای فایل فعال می‌ماند.")
    await callback.answer()
@router.callback_query(F.data == "menu:home")
async def home(callback: CallbackQuery):
    from plugins.core import main_menu
    await callback.message.answer("🏠 منوی اصلی", reply_markup=main_menu())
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
