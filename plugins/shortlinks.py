import os
from urllib.parse import quote

import aiohttp
from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import get_base_url
from storage import get_owned_file

PLUGIN_NAME = "ShrinkMe monetized short links"
router = Router(name="shortlinks")


@router.callback_query(F.data.startswith("short:create:"))
async def create_short(callback: CallbackQuery):
    token = callback.data.rsplit(":", 1)[1]
    record = get_owned_file(token, callback.from_user.id)
    base = get_base_url()
    api_token = os.getenv("SHRINKME_API_TOKEN", "").strip()
    if not record or not base:
        await callback.answer("فایل یا دامنه عمومی در دسترس نیست.", show_alert=True)
        return
    if not api_token:
        await callback.answer("کلید API در Railway تنظیم نشده است.", show_alert=True)
        return

    destination = f"{base}/d/{token}/{quote(record['filename'])}"
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                "https://shrinkme.io/api",
                params={"api": api_token, "url": destination},
            ) as response:
                data = await response.json(content_type=None)
        if data.get("status") != "success" or not data.get("shortenedUrl"):
            error = data.get("message", "خطای نامشخص از سرویس کوتاه‌کننده")
            if isinstance(error, list):
                error = "، ".join(map(str, error))
            await callback.answer(f"ساخت لینک ناموفق بود: {str(error)[:180]}", show_alert=True)
            return
        short_url = data["shortenedUrl"]
        await callback.message.answer(f"🔗 لینک دریافت فایل:\n{short_url}")
        await callback.answer("لینک درآمدزا ساخته شد.")
    except Exception:
        await callback.answer("ارتباط با ShrinkMe برقرار نشد؛ دوباره تلاش کن.", show_alert=True)
