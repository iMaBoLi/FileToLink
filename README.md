# FileToLink

ربات تلگرام تبدیل فایل به لینک دانلود مستقیم، همراه با وب‌سرور سبک.

## امکانات
- دریافت فایل، عکس، ویدئو، صوت، گیف، ویس، ویدئوی گرد و استیکر
- ساخت لینک دانلود مستقیم با شناسه تصادفی و غیرقابل حدس
- حفظ نام اصلی فایل هنگام دانلود
- فهرست ۱۰ فایل آخر هر کاربر با دستور /myfiles
- آمار تعداد فایل‌ها، حجم ذخیره‌شده و دانلودها با دستور /stats
- حذف فایل‌های خود کاربر با دستور /delete TOKEN
- ذخیره اطلاعات فایل‌ها در SQLite
- پشتیبانی از Railway و متغیر RAILWAY_PUBLIC_DOMAIN

## راه‌اندازی محلی
```bash
git clone https://github.com/iMaBoLi/FileToLink.git
cd FileToLink
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

مقدار BOT_TOKEN را در فایل .env قرار بده و برنامه را اجرا کن:

```bash
set -a
source .env
set +a
python app.py
```

## دیپلوی در Railway
1. ریپو را به Railway متصل کن.
2. در Variables فقط BOT_TOKEN را تنظیم کن.
3. در Settings → Networking گزینه Generate Domain را بزن.
4. یک Volume بساز و آن را روی مسیر /app/storage متصل کن.
5. مقدار STORAGE_DIR را روی /app/storage قرار بده و سرویس را Deploy کن.

برنامه دامنه را از RAILWAY_PUBLIC_DOMAIN می‌خواند.

## متغیرهای محیطی

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| BOT_TOKEN | ضروری | توکن BotFather |
| BASE_URL | خالی | آدرس عمومی؛ در Railway معمولاً خودکار تشخیص داده می‌شود |
| HOST | 0.0.0.0 | آدرس اتصال وب‌سرور |
| PORT | 8000 | پورت وب‌سرور؛ Railway مقدار مناسب را تنظیم می‌کند |
| STORAGE_DIR | ./storage | مسیر ذخیره فایل و دیتابیس |
| MAX_FILE_SIZE_MB | 20 | حداکثر حجم هر فایل |
| MAX_FILES_PER_USER | 0 | سقف فایل هر کاربر؛ صفر یعنی نامحدود |

## نکات
- Bot API استاندارد تلگرام امکان دانلود فایل تا ۲۰ مگابایت را برای ربات فراهم می‌کند.
- برای ماندگاری فایل‌ها و دیتابیس پس از Deploy مجدد، حتماً Volume متصل کن.
- هرکس لینک را داشته باشد می‌تواند فایل را دانلود کند؛ فایل حساس ارسال نکن.
- این نسخه فایل‌ها را خودکار منقضی نمی‌کند؛ فضای Volume را مدیریت کن.
