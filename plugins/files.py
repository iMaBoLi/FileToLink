import re
from urllib.parse import quote

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import get_base_url
from storage import (
    count_user_files,
    delete_file,
    get_owned_file,
    list_user_files,
    rename_file,
    user_stats,
)

PLUGIN_NAME = "File manager"


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


def valid_token(token: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token))


router = Router(name="files")


@router.message(Command("myfiles"))
async def my_files(message: Message):
    rows = list_user_files(message.from_user.id, 10)
    if not rows:
        await message.answer("هنوز فایلی آپلود نکردی.")
        return
    base_url = get_base_url()
    lines = ["آخرین فایل‌های تو:"]
    for item in rows:
        lines.append(f"• {item['filename']} ({format_size(item['size'])})")
        if base_url:
            lines.append(f"{base_url}/d/{item['token']}/{quote(item['filename'])}")
        lines.append(f"شناسه: {item['token']}")
    await message.answer("\n".join(lines))


@router.message(Command("stats"))
async def stats(message: Message):
    data = user_stats(message.from_user.id)
    await message.answer(
        "آمار حساب تو 📊\n\n"
        f"تعداد فایل‌ها: {data['count']}\n"
        f"حجم کل: {format_size(data['bytes']) if data['bytes'] else '0 KB'}\n"
        f"تعداد دانلودها: {data['downloads']}"
    )


@router.message(Command("delete"))
async def remove_file(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not valid_token(parts[1].strip()):
        await message.answer("فرمت صحیح: /delete TOKEN")
        return
    if delete_file(parts[1].strip(), message.from_user.id):
        await message.answer("فایل حذف شد و لینک آن غیرفعال شد.")
    else:
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")


@router.message(Command("fileinfo"))
async def file_info(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not valid_token(parts[1].strip()):
        await message.answer("فرمت صحیح: /fileinfo TOKEN")
        return
    item = get_owned_file(parts[1].strip(), message.from_user.id)
    if not item:
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")
        return
    await message.answer(
        f"جزئیات فایل 📄\n\n"
        f"نام: {item['filename']}\n"
        f"حجم: {format_size(item['size'])}\n"
        f"نوع: {item.get('mime_type') or 'نامشخص'}\n"
        f"دانلودها: {item['downloads']}\n"
        f"زمان ثبت: {item['created_at']}\n"
        f"شناسه: {item['token']}"
    )


@router.message(Command("rename"))
async def rename(message: Message):
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or not valid_token(parts[1].strip()):
        await message.answer("فرمت صحیح: /rename TOKEN نام_جدید")
        return
    new_name = parts[2].strip()
    if not new_name or len(new_name) > 180 or any(ch in new_name for ch in "/\\\\"):
        await message.answer("نام فایل معتبر نیست (حداکثر ۱۸۰ نویسه و بدون / یا \\).")
        return
    if not rename_file(parts[1].strip(), message.from_user.id, new_name):
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")
        return
    await message.answer("نام فایل تغییر کرد. لینک قبلی همچنان معتبر است.")
