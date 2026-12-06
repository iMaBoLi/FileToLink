"""Per-user Persian and English localization."""
from storage import get_user_language

TEXTS = {
"fa": {
"choose_language":"🌐 زبان ربات را انتخاب کن:",
"language_saved":"✅ زبان ربات روی فارسی تنظیم شد.",
"language_button":"🌐 تغییر زبان",
"upload":"📤 ارسال فایل","files":"📁 فایل‌های من","stats":"📊 آمار من","subscribe":"🔐 خرید اشتراک","tools":"🧰 ابزارها","help":"❓ راهنما","channel":"📣 آرشیو کانال","admin":"🛠 پنل مدیریت",
"hello":"✨ سلام! به FileToLink خوش اومدی. 👋","intro":"هر فایل، عکس، ویدئو یا صوتی بفرستی، لینک دانلود مستقیم می‌گیری.","limit":"سقف تنظیم‌شده: {size} مگابایت","menu_hint":"از دکمه‌های زیر برای مدیریت فایل‌ها و ابزارها استفاده کن.",
"send_file":"📎 همین‌جا فایل، عکس، ویدئو یا صوتت رو ارسال کن.","no_files":"📁 هنوز فایلی آپلود نکردی.","recent_files":"📁 فایل‌های اخیرت","files_hint":"برای افزودن فایل به آرشیو ZIP روی آن بزن؛ می‌تونی چند فایل انتخاب کنی.","zip":"🗜 ساخت ZIP از انتخاب‌ها","clear":"🧹 پاک‌کردن انتخاب‌ها","delete":"🗑 حذف",
"stats_title":"📊 آمار حساب تو","count":"📁 تعداد فایل‌ها: {count}","total":"💾 حجم کل: {size}","downloads":"⬇️ تعداد دانلودها: {count}",
"help_title":"📘 راهنما","help_body":"فایل را ارسال کن تا لینک مستقیم بگیری.\nاز «فایل‌های من» چند فایل را انتخاب کن و ZIP بساز.\nدکمه‌های هر فایل هم ابزارهای مرتبط را اجرا می‌کنند.",
"tools_body":"🧰 ابزارها\n\nبرای ZIP چند فایل را از بخش فایل‌های من انتخاب کن. برای فشرده‌سازی اختصاصی، دکمه زیر فایل آپلودشده را بزن.","compress":"🗜 فشرده‌سازی","zip_add":"➕ افزودن به ZIP","save_channel":"💾 ذخیره در کانال پشتیبانی",
"channel_help":"📣 آرشیو کانال پشتیبانی مستقل از لینک‌سازی است. زیر فایل آپلودشده «ذخیره در کانال پشتیبانی» را بزن؛ سپس با /getfile شناسه فایل را هر زمان خواستی دریافت کن.",
"subscribe_sent":"✅ درخواستت برای ادمین ارسال شد. برای هماهنگی خرید اشتراک باهات تماس گرفته می‌شه.","subscribe_fail":"⚠️ ارسال درخواست ممکن نشد. کمی بعد دوباره امتحان کن.",
"download_label":"⬇️ دانلود فایل","download_text":"🔗 لینک دانلود مستقیم (برای کپی):\n{url}","upload_success":"✅ فایل با موفقیت روی سرور ذخیره شد.","file_name":"📄 نام: {name}","file_size":"📦 حجم: {size}","expiry":"⏳ حذف خودکار در {minutes} دقیقه",
"upload_prompt":"📋 مشخصات فایل برای آپلود","mime":"🧩 نوع: {mime}","not_saved":"فایل هنوز روی سرور ذخیره نشده است. برای ادامه تأیید کن.","confirm_upload":"✅ تأیید و آپلود روی سرور","cancel":"❌ لغو","rename":"✏️ تغییر نام فایل","direct_channel":"📣 فقط ذخیره در کانال (بدون سرور)","unsupported":"لطفاً یک فایل، عکس یا ویدئو ارسال کن. برای راهنما /help را بزن."
},
"en": {
"choose_language":"🌐 Choose your bot language:","language_saved":"✅ Bot language set to English.","language_button":"🌐 Change language",
"upload":"📤 Send a file","files":"📁 My files","stats":"📊 My stats","subscribe":"🔐 Subscription","tools":"🧰 Tools","help":"❓ Help","channel":"📣 Channel archive","admin":"🛠 Admin panel",
"hello":"✨ Welcome to FileToLink! 👋","intro":"Send any file, photo, video, or audio and get a direct download link.","limit":"Configured limit: {size} MB","menu_hint":"Use the buttons below to manage your files and tools.",
"send_file":"📎 Send your file, photo, video, or audio here.","no_files":"📁 You haven't uploaded any files yet.","recent_files":"📁 Your recent files","files_hint":"Tap a file to add it to a ZIP archive. You can select multiple files.","zip":"🗜 Create ZIP from selection","clear":"🧹 Clear selection","delete":"🗑 Delete",
"stats_title":"📊 Your account statistics","count":"📁 Files: {count}","total":"💾 Total size: {size}","downloads":"⬇️ Downloads: {count}",
"help_title":"📘 Help","help_body":"Send a file to get a direct link.\nSelect multiple files in My Files to create a ZIP.\nUse the buttons under each file for related tools.",
"tools_body":"🧰 Tools\n\nSelect files in My Files to create a ZIP. To compress a file, use the button under its upload message.","compress":"🗜 Compress","zip_add":"➕ Add to ZIP","save_channel":"💾 Save to support channel",
"channel_help":"📣 Channel archiving is separate from direct links. Tap “Save to support channel” under an uploaded file, then retrieve it anytime with /getfile CODE.",
"subscribe_sent":"✅ Your subscription request was sent to the admin. They will contact you to arrange it.","subscribe_fail":"⚠️ Could not send your request. Please try again later.",
"download_label":"⬇️ Download file","download_text":"🔗 Direct download link (copy it):\n{url}","upload_success":"✅ File successfully saved to the server.","file_name":"📄 Name: {name}","file_size":"📦 Size: {size}","expiry":"⏳ Auto-deletion in {minutes} minutes",
"upload_prompt":"📋 Upload preview","mime":"🧩 Type: {mime}","not_saved":"The file has not been saved yet. Confirm to continue.","confirm_upload":"✅ Confirm and upload","cancel":"❌ Cancel","rename":"✏️ Rename file","direct_channel":"📣 Save only to channel (no server)","unsupported":"Please send a file, photo, or video. Type /help for assistance."
}
}

def t(user_id, key, **values):
    language = get_user_language(user_id)
    value = TEXTS.get(language, TEXTS["fa"]).get(key, TEXTS["fa"].get(key, key))
    return value.format(**values) if values else value
