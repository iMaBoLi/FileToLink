from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ADMIN_ID, MAX_FILE_SIZE_MB
from storage import (
    delete_file, get_admin_stats, get_setting, get_subscription_request,
    set_setting, update_subscription_request,
)

PLUGIN_NAME = "Admin panel"
router = Router(name="admin")


def is_admin(user_id):
    return user_id == ADMIN_ID


def panel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 آمار کلی", callback_data="admin:stats"),
         InlineKeyboardButton(text="📁 مدیریت فایل‌ها", callback_data="admin:files")],
        [InlineKeyboardButton(text="📦 سقف حجم", callback_data="admin:size"),
         InlineKeyboardButton(text="⏱ زمان نگهداری", callback_data="admin:ttl")],
        [InlineKeyboardButton(text="👥 سقف فایل هر کاربر", callback_data="admin:userlimit"),
         InlineKeyboardButton(text="🧾 فرمت‌های مجاز", callback_data="admin:formats")],
        [InlineKeyboardButton(text="📣 کانال پشتیبانی", callback_data="admin:channel"),
         InlineKeyboardButton(text="💰 درآمد لینک‌ها", callback_data="admin:earnings")],
        [InlineKeyboardButton(text="⚙️ همه تنظیمات", callback_data="admin:settings")],
    ])


def admin_only(callback):
    return is_admin(callback.from_user.id)


@router.message(Command("admin"))
async def admin_command(message: Message):
    if is_admin(message.from_user.id):
        await message.answer("🛠 پنل مدیریت پیشرفته FileToLink", reply_markup=panel_keyboard())


@router.callback_query(F.data == "admin:open")
async def open_admin(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی مخصوص مدیر است.", show_alert=True)
        return
    await callback.message.answer("🛠 پنل مدیریت پیشرفته FileToLink", reply_markup=panel_keyboard())
    await callback.answer()


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    data = get_admin_stats()
    ttl = int(get_setting("file_ttl_seconds", "3600"))
    await callback.message.answer(
        "📊 گزارش کلی ربات\n\n"
        f"👥 کاربران دارای فایل: {data['users']}\n📁 تعداد فایل‌ها: {data['files']}\n"
        f"💾 حجم ذخیره‌شده: {data['bytes'] / (1024 ** 3):.2f} GB\n"
        f"⬇️ دانلودها: {data['downloads']}\n⏱ زمان نگهداری: {ttl // 60} دقیقه"
    )
    await callback.answer()


@router.callback_query(F.data == "admin:size")
async def size_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    current = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="۲۰۰ MB", callback_data="admin:setsize:200"),
         InlineKeyboardButton(text="۵۰۰ MB", callback_data="admin:setsize:500")],
        [InlineKeyboardButton(text="۱ GB", callback_data="admin:setsize:1024"),
         InlineKeyboardButton(text="۲۰۰۰ MB", callback_data="admin:setsize:2000")]
    ])
    await callback.message.answer(f"حداکثر حجم فعلی: {current} MB\nبرای مقدار دلخواه از /setsize عدد استفاده کن.", reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setsize:"))
async def set_size(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    size = int(callback.data.rsplit(":", 1)[1])
    set_setting("max_file_size_mb", str(size))
    await callback.message.answer(f"✅ سقف منطقی حجم روی {size} MB تنظیم شد.")
    await callback.answer()


@router.message(Command("setsize"))
async def set_custom_size(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or not 1 <= int(parts[1]) <= 2000:
        await message.answer("استفاده: /setsize 350 (بین ۱ تا ۲۰۰۰ مگابایت)")
        return
    set_setting("max_file_size_mb", parts[1])
    await message.answer(f"✅ سقف حجم روی {parts[1]} MB تنظیم شد.")


@router.callback_query(F.data == "admin:ttl")
async def ttl_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    current = int(get_setting("file_ttl_seconds", "3600"))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="۱۵ دقیقه", callback_data="admin:setttl:900"),
         InlineKeyboardButton(text="۱ ساعت", callback_data="admin:setttl:3600")],
        [InlineKeyboardButton(text="۶ ساعت", callback_data="admin:setttl:21600"),
         InlineKeyboardButton(text="۲۴ ساعت", callback_data="admin:setttl:86400")],
        [InlineKeyboardButton(text="۷ روز", callback_data="admin:setttl:604800")]
    ])
    await callback.message.answer(f"زمان فعلی: {current // 60} دقیقه\nمقدار دلخواه: /setttl ثانیه", reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setttl:"))
async def set_ttl(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    seconds = int(callback.data.rsplit(":", 1)[1])
    set_setting("file_ttl_seconds", str(seconds))
    await callback.message.answer(f"✅ زمان نگهداری فایل‌های جدید: {seconds // 60} دقیقه")
    await callback.answer()


@router.message(Command("setttl"))
async def set_custom_ttl(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or not 60 <= int(parts[1]) <= 604800:
        await message.answer("استفاده: /setttl 3600 (بین ۶۰ تا ۶۰۴۸۰۰ ثانیه)")
        return
    set_setting("file_ttl_seconds", parts[1])
    await message.answer(f"✅ زمان نگهداری روی {int(parts[1]) // 60} دقیقه تنظیم شد.")


@router.callback_query(F.data == "admin:userlimit")
async def user_limit_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    current = get_setting("max_files_per_user", "0")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="نامحدود", callback_data="admin:setuserlimit:0"),
         InlineKeyboardButton(text="۵ فایل", callback_data="admin:setuserlimit:5")],
        [InlineKeyboardButton(text="۱۰ فایل", callback_data="admin:setuserlimit:10"),
         InlineKeyboardButton(text="۲۵ فایل", callback_data="admin:setuserlimit:25")],
        [InlineKeyboardButton(text="۵۰ فایل", callback_data="admin:setuserlimit:50"),
         InlineKeyboardButton(text="۱۰۰ فایل", callback_data="admin:setuserlimit:100")]
    ])
    await callback.message.answer(f"محدودیت فعلی: {current}\nمقدار دلخواه: /setuserlimit عدد", reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setuserlimit:"))
async def set_user_limit(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    value = int(callback.data.rsplit(":", 1)[1])
    set_setting("max_files_per_user", str(value))
    await callback.message.answer(f"✅ سقف فایل هر کاربر: {value or 'نامحدود'}")
    await callback.answer()


@router.message(Command("setuserlimit"))
async def set_custom_user_limit(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) > 10000:
        await message.answer("استفاده: /setuserlimit 10 (صفر یعنی نامحدود)")
        return
    set_setting("max_files_per_user", parts[1])
    await message.answer("✅ محدودیت تعداد فایل ذخیره شد.")


@router.callback_query(F.data == "admin:formats")
async def formats_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    current = get_setting("allowed_extensions", "*")
    await callback.message.answer(f"فرمت‌های فعلی: {current}\nبرای تغییر: /setformats all یا /setformats .pdf,.zip,.mp4")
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
            await message.answer("فرمت نامعتبره.")
            return
        raw = ",".join(sorted(set(extensions)))
    set_setting("allowed_extensions", "*" if raw == "all" else raw)
    await message.answer("✅ فرمت‌های مجاز ذخیره شد.")


@router.callback_query(F.data == "admin:channel")
async def channel_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    from config import SUPPORT_CHANNEL_ID
    await callback.message.answer(
        "📣 آرشیو کانال پشتیبانی\n\n"
        f"شناسه فعلی: {SUPPORT_CHANNEL_ID or 'تنظیم نشده'}\n"
        "برای فعال‌سازی، متغیر SUPPORT_CHANNEL_ID را در Railway تنظیم کن و ربات را در کانال ادمین کن."
    )
    await callback.answer()


@router.callback_query(F.data == "admin:files")
async def admin_files(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    await callback.message.answer("برای حذف فایل هر کاربر از دستور زیر استفاده کن:\n/admin_delete TOKEN")
    await callback.answer()


@router.message(Command("admin_delete"))
async def admin_delete(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("استفاده: /admin_delete TOKEN")
        return
    if delete_file(parts[1].strip()):
        await message.answer("🗑 فایل حذف شد و لینک آن غیرفعال شد.")
    else:
        await message.answer("فایل پیدا نشد.")


@router.callback_query(F.data == "admin:earnings")
async def admin_earnings(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    await callback.message.answer(
        "💰 گزارش درآمد ShrinkMe\\n\\n"
        "مستندات رسمی اعلام می‌کند API فقط برای ساخت لینک کوتاه است و API عمومی برای خواندن موجودی یا درآمد حساب ارائه نشده است.\\n"
        "برای مشاهده درآمد واقعی و بازدیدهای تأییدشده، داشبورد حساب را باز کن: https://shrinkme.io/member/dashboard\\n\\n"
        "برای جلوگیری از نمایش عدد ساختگی، ربات درآمد را تخمین نمی‌زند."
    )
    await callback.answer()
@router.callback_query(F.data == "admin:settings")
async def settings_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer("⛔ دسترسی غیرمجاز", show_alert=True)
        return
    size = get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB))
    formats = get_setting("allowed_extensions", "*")
    ttl = int(get_setting("file_ttl_seconds", "3600"))
    limit = get_setting("max_files_per_user", "0")
    await callback.message.answer(
        "⚙️ تنظیمات فعلی\n\n"
        f"حداکثر حجم: {size} MB\nفرمت‌ها: {formats}\n"
        f"زمان نگهداری: {ttl // 60} دقیقه\n"
        f"سقف فایل هر کاربر: {limit}\n"
        "پاک‌سازی خودکار: فعال (هر ۶۰ ثانیه بررسی می‌شود)"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:req:"))
async def handle_request(callback: CallbackQuery):
    if not admin_only(callback):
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
