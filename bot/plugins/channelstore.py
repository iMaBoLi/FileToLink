import secrets

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot.config import SUPPORT_CHANNEL_ID, STORAGE_DIR
from bot.i18n import t
from bot.storage import get_channel_file, get_owned_file, save_channel_file, file_path

PLUGIN_NAME = "Support channel archive"
router = Router(name="channelstore")


@router.callback_query(F.data.startswith("channel:direct:"))
async def save_direct_to_channel(callback: CallbackQuery):
    if not SUPPORT_CHANNEL_ID:
        await callback.answer(t(callback.from_user.id, "channel_missing"), show_alert=True)
        return
    from bot.plugins.uploads import _pending
    pending_id = callback.data.rsplit(":", 1)[1]
    pending = _pending.pop((callback.from_user.id, pending_id), None)
    if not pending:
        await callback.answer(t(callback.from_user.id, "channel_request_expired"), show_alert=True)
        return
    media, filename, size, mime_type, source_chat_id, source_message_id = pending
    channel_id = int(SUPPORT_CHANNEL_ID) if SUPPORT_CHANNEL_ID.lstrip("-").isdigit() else SUPPORT_CHANNEL_ID
    await callback.answer(t(callback.from_user.id, "channel_saving"))
    try:
        copied = await callback.bot.copy_message(chat_id=channel_id, from_chat_id=source_chat_id, message_id=source_message_id)
        code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()
        save_channel_file(code, callback.from_user.id, filename, media.file_id, copied.message_id)
        await callback.message.edit_text(t(callback.from_user.id, "channel_direct_done", name=filename, code=code))
    except Exception:
        await callback.message.answer(t(callback.from_user.id, "channel_direct_failed"))


@router.callback_query(F.data.startswith("channel:save:"))
async def save_to_channel(callback: CallbackQuery):
    if not SUPPORT_CHANNEL_ID:
        await callback.answer(t(callback.from_user.id, "channel_missing_bot"), show_alert=True)
        return
    token = callback.data.rsplit(":", 1)[1]
    record = get_owned_file(token, callback.from_user.id)
    path = file_path(token, record["filename"]) if record else STORAGE_DIR / token
    if not record or not path.is_file():
        await callback.answer(t(callback.from_user.id, "channel_file_missing"), show_alert=True)
        return
    await callback.answer(t(callback.from_user.id, "channel_sending"))
    try:
        channel_id = int(SUPPORT_CHANNEL_ID) if SUPPORT_CHANNEL_ID.lstrip("-").isdigit() else SUPPORT_CHANNEL_ID
        sent = await callback.bot.send_document(
            chat_id=channel_id,
            document=FSInputFile(path, filename=record["filename"]),
            caption=t(callback.from_user.id, "channel_caption", name=record["filename"], user_id=callback.from_user.id)
        )
        code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()
        save_channel_file(code, callback.from_user.id, record["filename"], sent.document.file_id, sent.message_id)
        await callback.message.answer(t(callback.from_user.id, "channel_saved", code=code))
    except Exception:
        await callback.message.answer(t(callback.from_user.id, "channel_save_failed"))


@router.message(Command("getfile"))
async def get_saved_file(message: Message):
    uid = message.from_user.id
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(t(uid, "getfile_usage"))
        return
    record = get_channel_file(parts[1].strip().upper(), uid)
    if not record:
        await message.answer(t(uid, "getfile_missing"))
        return
    if not SUPPORT_CHANNEL_ID or not record.get("message_id"):
        await message.answer(t(uid, "channel_unavailable"))
        return
    channel_id = int(SUPPORT_CHANNEL_ID) if SUPPORT_CHANNEL_ID.lstrip("-").isdigit() else SUPPORT_CHANNEL_ID
    await message.bot.copy_message(chat_id=message.chat.id, from_chat_id=channel_id, message_id=record["message_id"])
