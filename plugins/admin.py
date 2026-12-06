from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ADMIN_ID, MAX_FILE_SIZE_MB
from storage import (
    get_admin_stats, get_setting, get_subscription_request,
    set_setting, update_subscription_request,
)

PLUGIN_NAME = "Admin panel"
router = Router(name="admin")


def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


def panel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 آمار کلی", callback_data="admin:stats")],
        [InlineKeyboardButton(text="📦 محدودیت حجم", callback_data="admin:size")],
        [InlineKeyboardButton(text="🧾 فرمت‌های مجاز", callback_data="admin:formats")],
        [InlineKeyboardButton(text="⚙️ وضعیت تنظیمات", callback_data="admin:settings")],
    ])


@router.message(Command("admin"))
async def admin_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer("🛠 پنل مدیریت FileToLink\nاز این بخش تنظیمات اصلی ربات رو کنترل کن.", reply_markup=panel_keyboard())


@router.callback_query(F.data == "admin:open")
async def open_admin(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی مخصوص مدیر است.", show_alert=True)
        return
    await callback.message.answer("🛠 پنل مدیریت FileToLink", reply_markup=panel_keyboard())
    await callback.answer()


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    data = get_admin_stats()
    await callback.message.answer(
        "📊 گزارش کلی ربات\n\n"
        f"👥 کاربران دارای فایل: {data['users']}\n"
        f"📁 تعداد فایل‌ها: {data['files']}\n"
        f"💾 حجم ذخیره‌شده: {data['bytes'] / (1024 ** 3):.2f} GB\n"
        f"⬇️ دانلودها: {data['downloads']}"
    )
    await callback.answer()


@router.callback_query(F.data == "admin:size")
async def size_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="۲۰۰ مگابایت", callback_data="admin:setsize:200"),
         InlineKeyboardButton(text="۵۰۰ مگابایت", callback_data="admin:setsize:500")],
        [InlineKeyboardButton(text="۱ گیگابایت", callback_data="admin:setsize:1024")],
    ])
    current = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    await callback.message.answer(f"حداکثر حجم فعلی: {current} MB\nمقدار جدید رو انتخاب کن:", reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setsize:"))
async def set_size(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    size = int(callback.data.rsplit(":", 1)[1])
    set_setting("max_file_size_mb", str(size))
    await callback.message.answer(f"✅ محدودیت منطقی فایل روی {size} MB تنظیم شد.")
    await callback.answer()


@router.callback_query(F.data == "admin:formats")
async def formats_info(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    current = get_setting("allowed_extensions", "*")
    await callback.message.answer(
        "🧾 مدیریت فرمت‌ها\n"
        f"وضعیت فعلی: {current}\n\n"
        "برای پذیرش همه فرمت‌ها: /setformats all\n"
        "برای محدود کردن: /setformats .pdf,.zip,.mp4,.jpg,.png"
    )
    await callback.answer()


@router.message(Command("setformats"))
async def set_formats(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("نمونه: /setformats all یا /setformats .pdf,.zip,.mp4")
        return
    raw = parts[1].strip().lower()
    if raw != "all":
        extensions = [item.strip() for item in raw.split(",") if item.strip()]
        if not extensions or any(not item.startswith(".") or len(item) > 12 for item in extensions):
            await message.answer("فرمت نامعتبره. نمونه: /setformats .pdf,.zip,.mp4")
            return
        raw = ",".join(sorted(set(extensions)))
    set_setting("allowed_extensions", "*" if raw == "all" else raw)
    await message.answer("✅ فهرست فرمت‌های مجاز ذخیره شد.")


@router.callback_query(F.data == "admin:settings")
async def settings_info(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    size = get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB))
    formats = get_setting("allowed_extensions", "*")
    await callback.message.answer(f"⚙️ تنظیمات فعلی\n\nحداکثر حجم: {size} MB\nفرمت‌ها: {formats}")
    await callback.answer()


@router.callback_query(F.data.startswith("admin:req:"))
async def handle_request(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    _, _, request_id, status = callback.data.split(":")
    request = get_subscription_request(int(request_id))
    if not request:
        await callback.answer("درخواست پیدا نشد.", show_alert=True)
        return
    update_subscription_request(int(request_id), status)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f"وضعیت درخواست #{request_id}: {status}")
    await callback.answer("ثبت شد.")
