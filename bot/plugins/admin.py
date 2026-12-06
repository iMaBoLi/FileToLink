import asyncio
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.config import ADMIN_ID, MAX_FILE_SIZE_MB, SUPPORT_CHANNEL_ID
from bot.i18n import t
from bot.storage import (
    delete_file, get_admin_stats, get_setting, get_subscription_request,
    set_setting, update_subscription_request, list_admin_users, get_admin_user, get_global_dashboard_stats,
)
from bot.advanced import set_account_plan, create_coupon, block_user, unblock_user, list_pending_reports, update_report_status, list_backup_runs, list_activity_logs
from bot.backup import run_backup

PLUGIN_NAME = "Admin panel"
router = Router(name="admin")


def is_admin(user_id):
    return user_id == ADMIN_ID


def panel_keyboard(user_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(user_id, "admin_stats"), callback_data="admin:stats"),
         InlineKeyboardButton(text=t(user_id, "admin_files"), callback_data="admin:files")],
        [InlineKeyboardButton(text=t(user_id, "admin_users"), callback_data="admin:users")],
        [InlineKeyboardButton(text=t(user_id, "admin_size"), callback_data="admin:size"),
         InlineKeyboardButton(text=t(user_id, "admin_ttl"), callback_data="admin:ttl")],
        [InlineKeyboardButton(text=t(user_id, "admin_userlimit"), callback_data="admin:userlimit"),
         InlineKeyboardButton(text=t(user_id, "admin_formats"), callback_data="admin:formats")],
        [InlineKeyboardButton(text=t(user_id, "admin_channel"), callback_data="admin:channel")],
        [InlineKeyboardButton(text=t(user_id, "admin_settings"), callback_data="admin:settings")],
    ])


def admin_only(callback):
    return is_admin(callback.from_user.id)


@router.message(Command("admin"))
async def admin_command(message: Message):
    if is_admin(message.from_user.id):
        await message.answer(t(message.from_user.id, "admin_title"), reply_markup=panel_keyboard(message.from_user.id))


@router.callback_query(F.data == "admin:open")
async def open_admin(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_only"), show_alert=True)
        return
    await callback.message.answer(t(callback.from_user.id, "admin_title"), reply_markup=panel_keyboard(callback.from_user.id))
    await callback.answer()


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    data = get_global_dashboard_stats()
    totals = data["totals"]
    ttl = int(get_setting("file_ttl_seconds", "3600"))
    base = t(callback.from_user.id, "admin_stats_text", users=totals["users"], files=totals["files"], bytes=f"{totals['bytes'] / (1024 ** 3):.2f}", downloads=totals["downloads"], minutes=ttl // 60)
    plans = " · ".join(f"{row['plan']}: {row['users']}" for row in data["plans"]) or "—"
    types = " · ".join(f"{key}: {value['count']}" for key, value in sorted(data["by_type"].items(), key=lambda item: item[1]["count"], reverse=True)[:8]) or "—"
    extended = t(callback.from_user.id, "admin_stats_extended",
                 profiles=data["known_profiles"], average=_format_admin_size(totals["average_size"]),
                 plans=plans, types=types)
    await callback.message.answer(base + "\n\n" + extended)
    await callback.answer()


@router.callback_query(F.data == "admin:users")
async def admin_users_panel(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    rows = list_admin_users(15)
    if not rows:
        await callback.message.answer(t(callback.from_user.id, "admin_users_empty"))
        await callback.answer()
        return
    lines = [t(callback.from_user.id, "admin_users_title")]
    for row in rows:
        name = " ".join(x for x in [row.get("first_name"), row.get("last_name")] if x) or "—"
        username = "@" + row["username"] if row.get("username") else "—"
        lines.append(t(callback.from_user.id, "admin_user_item", user_id=row["user_id"],
                       name=name, username=username, plan=row["plan"], files=row["file_count"],
                       size=_format_admin_size(row["used_bytes"]), downloads=row["downloads"]))
    lines.append(t(callback.from_user.id, "admin_users_hint"))
    await callback.message.answer("\n".join(lines))
    await callback.answer()


@router.callback_query(F.data == "admin:size")
async def size_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    current = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    labels = t(callback.from_user.id, "size_choices").split("|")
    values = [200, 500, 1024, 2000]
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=labels[0], callback_data=f"admin:setsize:{values[0]}"),
         InlineKeyboardButton(text=labels[1], callback_data=f"admin:setsize:{values[1]}")],
        [InlineKeyboardButton(text=labels[2], callback_data=f"admin:setsize:{values[2]}"),
         InlineKeyboardButton(text=labels[3], callback_data=f"admin:setsize:{values[3]}")]
    ])
    await callback.message.answer(t(callback.from_user.id, "size_current", size=current), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setsize:"))
async def set_size(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    size = int(callback.data.rsplit(":", 1)[1])
    set_setting("max_file_size_mb", str(size))
    await callback.message.answer(t(callback.from_user.id, "size_set", size=size))
    await callback.answer()


@router.message(Command("setsize"))
async def set_custom_size(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or not 1 <= int(parts[1]) <= 2000:
        await message.answer(t(message.from_user.id, "size_usage"))
        return
    set_setting("max_file_size_mb", parts[1])
    await message.answer(t(message.from_user.id, "size_set", size=parts[1]))


@router.callback_query(F.data == "admin:ttl")
async def ttl_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    current = int(get_setting("file_ttl_seconds", "3600"))
    labels = t(callback.from_user.id, "ttl_choices").split("|")
    values = [900, 3600, 21600, 86400, 604800]
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=labels[0], callback_data=f"admin:setttl:{values[0]}"),
         InlineKeyboardButton(text=labels[1], callback_data=f"admin:setttl:{values[1]}")],
        [InlineKeyboardButton(text=labels[2], callback_data=f"admin:setttl:{values[2]}"),
         InlineKeyboardButton(text=labels[3], callback_data=f"admin:setttl:{values[3]}")],
        [InlineKeyboardButton(text=labels[4], callback_data=f"admin:setttl:{values[4]}")]
    ])
    await callback.message.answer(t(callback.from_user.id, "ttl_current", minutes=current // 60), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setttl:"))
async def set_ttl(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    seconds = int(callback.data.rsplit(":", 1)[1])
    set_setting("file_ttl_seconds", str(seconds))
    await callback.message.answer(t(callback.from_user.id, "ttl_set", minutes=seconds // 60))
    await callback.answer()


@router.message(Command("setttl"))
async def set_custom_ttl(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or not 60 <= int(parts[1]) <= 604800:
        await message.answer(t(message.from_user.id, "ttl_usage"))
        return
    set_setting("file_ttl_seconds", parts[1])
    await message.answer(t(message.from_user.id, "ttl_set", minutes=int(parts[1]) // 60))


@router.callback_query(F.data == "admin:userlimit")
async def user_limit_menu(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    current = get_setting("max_files_per_user", "0")
    labels = t(callback.from_user.id, "userlimit_choices").split("|")
    values = [0, 5, 10, 25, 50, 100]
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=labels[0], callback_data=f"admin:setuserlimit:{values[0]}"),
         InlineKeyboardButton(text=labels[1], callback_data=f"admin:setuserlimit:{values[1]}")],
        [InlineKeyboardButton(text=labels[2], callback_data=f"admin:setuserlimit:{values[2]}"),
         InlineKeyboardButton(text=labels[3], callback_data=f"admin:setuserlimit:{values[3]}")],
        [InlineKeyboardButton(text=labels[4], callback_data=f"admin:setuserlimit:{values[4]}"),
         InlineKeyboardButton(text=labels[5], callback_data=f"admin:setuserlimit:{values[5]}")]
    ])
    await callback.message.answer(t(callback.from_user.id, "userlimit_current", limit=current), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:setuserlimit:"))
async def set_user_limit(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    value = int(callback.data.rsplit(":", 1)[1])
    set_setting("max_files_per_user", str(value))
    await callback.message.answer(t(callback.from_user.id, "userlimit_set", limit=t(callback.from_user.id, "unlimited") if value == 0 else value))
    await callback.answer()


@router.message(Command("setuserlimit"))
async def set_custom_user_limit(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) > 10000:
        await message.answer(t(message.from_user.id, "userlimit_usage"))
        return
    set_setting("max_files_per_user", parts[1])
    await message.answer(t(message.from_user.id, "userlimit_saved"))


FORMAT_PRESETS = [".pdf", ".zip", ".7z", ".rar", ".jpg", ".jpeg", ".png", ".webp",
                  ".mp4", ".mkv", ".mp3", ".wav", ".docx", ".xlsx", ".pptx", ".txt", ".apk"]


def formats_keyboard(user_id, current):
    if current == "*":
        allowed = set(FORMAT_PRESETS)
    elif current.startswith("!"):
        allowed = set(FORMAT_PRESETS) - {x.strip() for x in current[1:].split(",") if x.strip()}
    else:
        allowed = {x.strip() for x in current.split(",") if x.strip()}
    rows = []
    for index in range(0, len(FORMAT_PRESETS), 2):
        row = []
        for ext in FORMAT_PRESETS[index:index + 2]:
            mark = "🟢" if ext in allowed else "⚪"
            row.append(InlineKeyboardButton(text=f"{mark} {ext}", callback_data=f"admin:formats:toggle:{ext[1:]}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🌐 " + t(user_id, "formats_all"), callback_data="admin:formats:all")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "admin:formats")
async def formats_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    current = get_setting("allowed_extensions", "*")
    await callback.message.answer(t(callback.from_user.id, "formats_current", formats=current),
                                  reply_markup=formats_keyboard(callback.from_user.id, current))
    await callback.answer()


@router.callback_query(F.data == "admin:formats:all")
async def formats_allow_all(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    set_setting("allowed_extensions", "*")
    await callback.message.edit_reply_markup(reply_markup=formats_keyboard(callback.from_user.id, "*"))
    await callback.answer(t(callback.from_user.id, "formats_all_saved"))


@router.callback_query(F.data.startswith("admin:formats:toggle:"))
async def formats_toggle(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    extension = "." + callback.data.rsplit(":", 1)[1].lower()
    if extension not in FORMAT_PRESETS:
        await callback.answer(t(callback.from_user.id, "formats_invalid"), show_alert=True)
        return
    current = get_setting("allowed_extensions", "*")
    if current == "*":
        blocked = {extension}
        value = "!" + ",".join(sorted(blocked))
    elif current.startswith("!"):
        blocked = {x.strip() for x in current[1:].split(",") if x.strip()}
        if extension in blocked:
            blocked.remove(extension)
        else:
            blocked.add(extension)
        value = "!" + ",".join(sorted(blocked)) if blocked else "*"
    else:
        allowed = {x.strip() for x in current.split(",") if x.strip()}
        if extension in allowed:
            allowed.remove(extension)
        else:
            allowed.add(extension)
        value = ",".join(sorted(allowed)) if allowed else ".none"
    set_setting("allowed_extensions", value)
    await callback.message.edit_reply_markup(reply_markup=formats_keyboard(callback.from_user.id, value))
    await callback.answer(t(callback.from_user.id, "formats_saved"))


@router.message(Command("setformats"))
async def set_formats(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(t(message.from_user.id, "formats_example"))
        return
    raw = parts[1].strip().lower()
    if raw != "all":
        extensions = [item.strip() for item in raw.split(",") if item.strip()]
        if not extensions or any(not item.startswith(".") or len(item) > 12 for item in extensions):
            await message.answer(t(message.from_user.id, "formats_invalid"))
            return
        raw = ",".join(sorted(set(extensions)))
    set_setting("allowed_extensions", "*" if raw == "all" else raw)
    await message.answer(t(message.from_user.id, "formats_saved"))


@router.callback_query(F.data == "admin:channel")
async def channel_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    channel = SUPPORT_CHANNEL_ID or t(callback.from_user.id, "not_set")
    await callback.message.answer(t(callback.from_user.id, "channel_info", channel=channel))
    await callback.answer()


@router.callback_query(F.data == "admin:files")
async def admin_files(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    await callback.message.answer(t(callback.from_user.id, "admin_file_help"))
    await callback.answer()


@router.message(Command("admin_delete"))
async def admin_delete(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(t(message.from_user.id, "admin_delete_usage"))
        return
    if delete_file(parts[1].strip()):
        await message.answer(t(message.from_user.id, "admin_deleted"))
    else:
        await message.answer(t(message.from_user.id, "file_not_found"))


@router.callback_query(F.data == "admin:settings")
async def settings_info(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    size = get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB))
    formats = get_setting("allowed_extensions", "*")
    ttl = int(get_setting("file_ttl_seconds", "3600"))
    limit = get_setting("max_files_per_user", "0")
    await callback.message.answer(t(callback.from_user.id, "settings_text", size=size, formats=formats, minutes=ttl // 60, limit=limit))
    await callback.answer()


@router.callback_query(F.data.startswith("admin:req:"))
async def handle_request(callback: CallbackQuery):
    if not admin_only(callback):
        await callback.answer(t(callback.from_user.id, "admin_denied"), show_alert=True)
        return
    _, _, request_id, status = callback.data.split(":")
    request = get_subscription_request(int(request_id))
    if not request:
        await callback.answer(t(callback.from_user.id, "request_not_found"), show_alert=True)
        return
    update_subscription_request(int(request_id), status)
    if status == "reviewed":
        set_account_plan(request["user_id"], "premium", 20 * 1024**3, 2 * 1024**3, 500)
        try:
            await callback.bot.send_message(request["user_id"], "اشتراک ویژه شما فعال شد: ۲۰ گیگابایت فضا، حداکثر ۲ گیگابایت برای هر فایل و ۵۰۰ فایل.")
        except Exception:
            pass
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(t(callback.from_user.id, "request_status", id=request_id, status=t(callback.from_user.id, status)))
    await callback.answer(t(callback.from_user.id, "saved"))


@router.message(Command("setplan"))
async def set_plan_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 5 or not parts[1].isdigit() or not all(x.isdigit() for x in parts[2:]):
        await message.answer(t(message.from_user.id, "plan_usage"))
        return
    user_id, storage_gb, file_mb, count = map(int, parts[1:])
    if not (1 <= storage_gb <= 10000 and 1 <= file_mb <= 2000 and 1 <= count <= 100000):
        await message.answer(t(message.from_user.id, "plan_range"))
        return
    set_account_plan(user_id, "premium", storage_gb * 1024**3, file_mb * 1024**2, count)
    await message.answer(t(message.from_user.id, "plan_saved", user_id=user_id))


@router.message(Command("setcoupon"))
async def set_coupon_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) not in (3, 4) or not parts[2].isdigit():
        await message.answer(t(message.from_user.id, "coupon_usage"))
        return
    percent = int(parts[2])
    max_uses = int(parts[3]) if len(parts) == 4 and parts[3].isdigit() else 0
    if not 1 <= percent <= 100 or (len(parts) == 4 and not parts[3].isdigit()):
        await message.answer(t(message.from_user.id, "coupon_percent"))
        return
    create_coupon(parts[1], percent, max_uses)
    await message.answer(t(message.from_user.id, "coupon_created", code=parts[1].upper(), percent=percent))


@router.message(Command("blockuser"))
async def block_user_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(t(message.from_user.id, "block_usage"))
        return
    block_user(int(parts[1]), parts[2] if len(parts) > 2 else "")
    await message.answer(t(message.from_user.id, "blocked"))


@router.message(Command("unblockuser"))
async def unblock_user_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer(t(message.from_user.id, "unblock_usage"))
        return
    await message.answer(t(message.from_user.id, "unblocked") if unblock_user(int(parts[1])) else t(message.from_user.id, "not_blocked"))



@router.message(Command("reports"))
async def reports_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    rows = list_pending_reports()
    if not rows:
        await message.answer(t(message.from_user.id, "reports_empty"))
        return
    lines = [t(message.from_user.id, "reports_title")]
    for item in rows:
        lines.append(t(message.from_user.id, "reports_item", id=item["id"], token=item["token"], user_id=item["reporter_id"], reason=item["reason"]))
    lines.append(t(message.from_user.id, "reports_help"))
    await message.answer("\n".join(lines))


@router.message(Command("reportdone"))
async def report_done_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in {"reviewed", "rejected"}:
        await message.answer(t(message.from_user.id, "reportdone_usage"))
        return
    ok = update_report_status(int(parts[1]), parts[2])
    await message.answer(t(message.from_user.id, "reportdone_saved") if ok else t(message.from_user.id, "reportdone_missing"))


@router.message(Command("backupnow"))
async def backup_now_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    try:
        result = await asyncio.to_thread(run_backup)
        if result.get("ok"):
            await message.answer(t(message.from_user.id, "backup_success", key=result["key"]))
        else:
            await message.answer(t(message.from_user.id, "backup_not_configured"))
    except Exception:
        await message.answer(t(message.from_user.id, "backup_failed"))


@router.message(Command("backups"))
async def backups_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    rows = list_backup_runs(10)
    if not rows:
        await message.answer(t(message.from_user.id, "backup_history_empty"))
        return
    lines = [t(message.from_user.id, "backup_history_title")]
    for row in rows:
        lines.append(t(message.from_user.id, "backup_history_item",
                       id=row["id"], status=row["status"],
                       details=row["details"][:120], created=row["created_at"]))
    await message.answer("\n".join(lines))


@router.message(Command("activity"))
async def activity_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) > 2 or (len(parts) == 2 and not parts[1].isdigit()):
        await message.answer(t(message.from_user.id, "activity_usage"))
        return
    user_id = int(parts[1]) if len(parts) == 2 else None
    rows = list_activity_logs(user_id, 20)
    if not rows:
        await message.answer(t(message.from_user.id, "activity_empty"))
        return
    lines = [t(message.from_user.id, "activity_title")]
    for row in rows:
        lines.append(t(message.from_user.id, "activity_item",
                       id=row["id"], user_id=row["user_id"], action=row["action"],
                       details=row["details"][:120], created=row["created_at"]))
    await message.answer("\n".join(lines))



def _format_admin_size(value):
    value = int(value or 0)
    if value >= 1024 ** 3:
        return f"{value / (1024 ** 3):.2f} GB"
    if value >= 1024 ** 2:
        return f"{value / (1024 ** 2):.1f} MB"
    return f"{value / 1024:.1f} KB"


@router.message(Command("users"))
async def users_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else None
    rows = list_admin_users(25, query)
    if not rows:
        await message.answer(t(message.from_user.id, "admin_users_empty"))
        return
    lines = [t(message.from_user.id, "admin_users_title")]
    for row in rows:
        name = " ".join(x for x in [row.get("first_name"), row.get("last_name")] if x) or "—"
        username = "@" + row["username"] if row.get("username") else "—"
        lines.append(t(message.from_user.id, "admin_user_item", user_id=row["user_id"],
                       name=name, username=username, plan=row["plan"],
                       files=row["file_count"], size=_format_admin_size(row["used_bytes"]),
                       downloads=row["downloads"]))
    await message.answer("\n".join(lines))


@router.message(Command("user"))
async def user_command(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer(t(message.from_user.id, "admin_user_usage"))
        return
    row = get_admin_user(int(parts[1]))
    if not row:
        await message.answer(t(message.from_user.id, "admin_user_missing"))
        return
    name = " ".join(x for x in [row.get("first_name"), row.get("last_name")] if x) or "—"
    username = "@" + row["username"] if row.get("username") else "—"
    await message.answer(t(message.from_user.id, "admin_user_detail",
        user_id=row["user_id"], name=name, username=username, plan=row["plan"],
        language=row.get("language_code") or "—", premium="yes" if row.get("is_premium") else "no",
        files=row["file_count"], size=_format_admin_size(row["used_bytes"]),
        downloads=row["downloads"], storage=_format_admin_size(row["storage_limit"]),
        file_limit=_format_admin_size(row["file_size_limit"]), count_limit=row["file_count_limit"],
        created=row["created_at"], last_seen=row.get("last_seen") or "—"))
