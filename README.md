# FileToLink

ربات تلگرام تبدیل فایل به لینک دانلود مستقیم، با Docker و معماری پلاگینی.

## امکانات
- دریافت فایل، عکس، ویدئو، صوت، گیف، ویس، ویدئوی گرد و استیکر
- لینک دانلود مستقیم با شناسه تصادفی
- مدیریت فایل‌ها: /myfiles، /fileinfo، /rename، /delete
- آمار حجم و دانلودها با /stats
- ابزارهای /ping و /id و فهرست پلاگین‌ها با /plugins
- بارگذاری خودکار پلاگین‌ها از پوشه bot/plugins
- پشتیبانی از SQLite یا PostgreSQL
- ساخت خودکار دیتابیس و جدول‌ها هنگام شروع
- اجرای خودکار با Docker در Railway؛ بدون ترمینال و Clone دستی
- ذخیره فایل‌ها روی Railway Volume

## استقرار خودکار روی Railway از GitHub

1. وارد Railway شو و **New Project** را بزن.
2. **Deploy from GitHub Repo** را انتخاب کن و ریپوی `iMaBoLi/FileToLink` را وصل کن.
3. Railway فایل `Dockerfile` را تشخیص می‌دهد و خودش Image را Build و اجرا می‌کند.
4. در سرویس ربات، بخش **Variables**، متغیر `BOT_TOKEN` را اضافه کن و توکن جدید BotFather را قرار بده.
5. در **Settings → Networking** گزینه **Generate Domain** را بزن تا لینک‌های دانلود ساخته شوند.
6. برای نگهداری فایل‌های واقعی، یک Volume به سرویس وصل کن و Mount Path را `/app/storage` بگذار.

نیازی به نصب Python، اجرای دستور در ترمینال، Clone دستی، یا فایل `.env` نیست. با هر Push به شاخه متصل‌شده، Railway می‌تواند به‌صورت خودکار Deploy جدید انجام دهد (در صورت فعال بودن Auto Deploy).

## اتصال PostgreSQL ساخته‌شده از Railway

PostgreSQL را برای اطلاعات فایل‌ها، مالکیت، آمار دانلود و نام‌ها استفاده می‌کنیم. برای این کار:

1. در Project Canvas روی **New** بزن و **Database → PostgreSQL** را انتخاب کن (یا از قالب/تمپلیت PostgreSQL استفاده کن).
2. منتظر بمان تا سرویس PostgreSQL آماده شود.
3. وارد سرویس ربات شو و بخش **Variables** را باز کن.
4. یک Reference Variable بساز:
   - نام متغیر در سرویس ربات: `DATABASE_URL`
   - مقدار: مقدار متغیر `DATABASE_URL` سرویس PostgreSQL، معمولاً با انتخاب آن از لیست متغیرهای مرجع Railway یا نوشتن `${{Postgres.DATABASE_URL}}`.
5. Deploy مجدد را انجام بده.

برنامه در اولین اجرا جدول‌ها و ایندکس لازم را خودش در PostgreSQL می‌سازد. نیازی به ساخت دستی جدول یا اجرای SQL نیست. اگر `DATABASE_URL` تنظیم نشده باشد، برنامه به SQLite برمی‌گردد.

> نام سرویس ممکن است در عبارت مرجع متفاوت باشد. اگر سرویس دیتابیس را مثلاً `PostgresDB` نامیده‌ای، از نام واقعی همان سرویس در Reference Variable استفاده کن.

## چرا PostgreSQL و نه Redis؟

PostgreSQL دیتابیس اصلی مناسب این پروژه است: اطلاعات فایل‌ها، شناسه کاربر، نام، حجم و شمارنده دانلودها ساختار رابطه‌ای دارند. Redis بیشتر برای کش و صف کارهاست و جایگزین مناسبی برای دیتابیس اصلی این ربات نیست. در این نسخه Redis لازم نیست.

## نکته مهم درباره فایل‌ها و Volume

PostgreSQL فقط **اطلاعات و مشخصات فایل‌ها** را نگه می‌دارد؛ محتوای فایل آپلودی روی دیسک ذخیره می‌شود. برای اینکه لینک‌های دانلود بعد از Deploy یا Restart همچنان کار کنند، Volume لازم است:

1. در Project Canvas سرویس ربات را انتخاب کن.
2. از گزینه **Attach Volume** یک Volume بساز.
3. Mount Path را دقیقاً `/app/storage` قرار بده.
4. Deploy را اجرا کن.

برنامه مسیر Volume را خودکار از Railway می‌خواند. نیازی به متغیر `STORAGE_DIR` نیست. اگر Volume نداشته باشی، ممکن است فایل‌های آپلودی با Deploy جدید از بین بروند، حتی اگر اطلاعاتشان در PostgreSQL باقی بماند.

## راه‌اندازی محلی (اختیاری)

```bash
pip install -r requirements.txt
export BOT_TOKEN='YOUR_BOT_TOKEN'
python3 -m bot
```

نیازی به `.env` نیست. اگر `DATABASE_URL` تنظیم نشود، SQLite در پوشه storage ساخته می‌شود.

## سیستم پلاگین

هر پلاگین یک فایل مستقل در پوشه `bot/plugins/` است و باید `router` از نوع Aiogram Router داشته باشد:

```python
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

PLUGIN_NAME = "My plugin"
router = Router(name="my_plugin")


@router.message(Command("hello"))
async def hello(message: Message):
    await message.answer("سلام از پلاگین!")
```

فایل `bot/plugins/my_plugin.py` را Commit کن؛ در Deploy بعدی خودکار بارگذاری می‌شود. برای غیرفعال‌کردن پلاگین‌ها از متغیر `PLUGINS_DISABLED` و نام فایل‌ها با کاما استفاده کن، مثل `utility,my_plugin`.

## دستورها

| دستور | کاربرد |
|---|---|
| /start، /help | شروع و راهنما |
| /myfiles | ۱۰ فایل آخر |
| /stats | آمار فایل‌های کاربر |
| /fileinfo TOKEN | جزئیات فایل |
| /rename TOKEN نام_جدید | تغییر نام |
| /delete TOKEN | حذف فایل |
| /plugins | پلاگین‌های فعال |
| /getfile CODE | دریافت فایل ذخیره‌شده در کانال پشتیبانی |
| /ping | تست پاسخ‌گویی |
| /id | شناسه کاربر و گفتگو |

## متغیرهای محیطی

| متغیر | کاربرد |
|---|---|
| BOT_TOKEN | توکن ربات (ضروری) |
| DATABASE_URL | آدرس PostgreSQL؛ در نبود آن SQLite استفاده می‌شود |
| PORT | پورت وب‌سرور؛ Railway آن را تنظیم می‌کند |
| HOST | پیش‌فرض 0.0.0.0 |
| STORAGE_DIR | مسیر ذخیره فایل؛ پیش‌فرض مسیر Volume یا ./storage |
| BASE_URL | اختیاری؛ دامنه Railway خودکار تشخیص داده می‌شود |
| MAX_FILE_SIZE_MB | سقف حجم هر فایل؛ پیش‌فرض 200 |
| MAX_FILES_PER_USER | سقف تعداد فایل هر کاربر؛ پیش‌فرض 0 یعنی نامحدود |
| SUPPORT_CHANNEL_ID | شناسه کانال آرشیو؛ ربات باید در کانال ادمین باشد |
| PLUGINS_DISABLED | نام پلاگین‌های غیرفعال، جداشده با کاما |

## نکات امنیتی و محدودیت‌ها
- توکن ربات را فقط در Railway Variables قرار بده، نه در GitHub.
- هرکس لینک فایل را داشته باشد می‌تواند آن را دانلود کند.
- Bot API استاندارد تلگرام محدودیت دانلود فایل دارد؛ این نسخه از حد ۲۰ مگابایت استفاده می‌کند.
- برای ماندگاری محتوای فایل‌ها، Volume ضروری است؛ PostgreSQL جایگزین Volume نیست.


## Admin panel, subscriptions, formats, and compression

- Set `ADMIN_ID=6565468407` in Railway Variables (the repository also uses this as its default main admin ID).
- The `/admin` command opens the protected admin panel. It includes global file statistics, upload-size presets, and accepted-extension settings.
- Users can request a subscription from the inline menu. The bot forwards the request and Telegram profile details to the main admin; payment is arranged manually.
- The default configured upload limit is 200 MB. Telegram's hosted Bot API still limits file downloads to 20 MB. To receive files above 20 MB, deploy a Telegram Local Bot API Server and set `TELEGRAM_API_BASE` to its reachable HTTP(S) base URL. Without it, files above 20 MB are rejected with an explanation.
- Upload progress is displayed while the bot downloads the file.
- The compression button supports common images through Pillow, video/audio through FFmpeg, and other file types through ZIP compression. Compression replaces the stored copy only when the result is smaller.
- The Docker image installs FFmpeg automatically; Pillow is installed from `requirements.txt`.

### Runtime settings

- `/setformats all` allows all file extensions.
- `/setformats .pdf,.zip,.mp4,.jpg,.png` restricts uploads to the listed extensions.
- The `/admin` format keyboard can toggle common extensions individually; when all formats are enabled, a toggle excludes only the selected extension.
- The admin panel can change the configured per-file size to 200 MB, 500 MB, or 1 GB. Actual Telegram download limits still depend on whether a Local Bot API Server is configured.


## Enable Telegram Local Bot API on Railway (files above 20 MB)

The repository includes a separate Local Bot API service Dockerfile at `telegram-api/Dockerfile`. Deploy it as a second Railway service in the same project and environment:

1. In Railway, add a new service from the same GitHub repository.
2. In that service's Settings, set the Dockerfile path to `/telegram-api/Dockerfile` (or `telegram-api/Dockerfile` if the UI expects a repository-relative path).
3. Add variables `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` using the values from `my.telegram.org`. Do not put these secrets in GitHub.
4. Attach a Railway Volume to this API service at `/var/lib/telegram-bot-api`.
5. Do not generate a public domain. The service is only needed over Railway private networking.
6. Name the service `telegram-api` (or use its actual private domain in the next step), deploy it, and wait until its logs show the server is listening on port 8081.
7. In the FileToLink service, set `TELEGRAM_API_BASE=http://telegram-api.railway.internal:8081` (replace the hostname if the API service has a different private domain), then deploy FileToLink.

On the first FileToLink startup with `TELEGRAM_API_BASE` configured, the app calls Telegram's cloud `logOut` method once before connecting to the local API. A marker is stored in the existing FileToLink storage volume to prevent repeating this migration on later restarts. Keep the FileToLink storage volume attached. Do not run another instance of this bot against the cloud Bot API after migration.

Telegram Local Bot API in `--local` mode removes the cloud download size limit and supports uploads up to 2000 MB. The FileToLink app's own configured limit still applies. The Local Bot API server is built from the official `tdlib/telegram-bot-api` source.

## قابلیت‌های نسخه جدید

- قبل از ذخیره روی سرور، نام، حجم و نوع فایل نمایش داده می‌شود و کاربر باید آپلود را تأیید کند.
- کاربر می‌تواند به‌جای سرور، فایل را مستقیماً به کانال پشتیبانی کپی کند. این مسیر فایل را در Volume سرور ذخیره نمی‌کند.
- برای آرشیو کانالی، متغیر `SUPPORT_CHANNEL_ID` را در Railway تنظیم کن و ربات را در کانال ادمین کن. کاربران می‌توانند با `/getfile CODE` فایل آرشیوشده خودشان را بازیابی کنند.
- فایل‌های سروری به‌صورت پیش‌فرض یک ساعت پس از آپلود منقضی می‌شوند؛ پاک‌سازی هر ۶۰ ثانیه اجرا می‌شود و لینک مستقیم پس از انقضا غیرفعال می‌شود.
- در «فایل‌های من» برای هر فایل دکمه حذف با تأیید نهایی وجود دارد.
- پنل `/admin` شامل سقف حجم (تا ۲۰۰۰ مگابایت)، زمان نگهداری، سقف تعداد فایل کاربر، فرمت‌های مجاز، آمار، وضعیت کانال و حذف فایل است.
- دستورهای مدیریتی: `/setsize MB`، `/setttl SECONDS`، `/setuserlimit COUNT`، `/setformats all` و `/admin_delete TOKEN`.


## زبان ربات
- هر کاربر می‌تواند از منوی اصلی زبان فارسی یا English را انتخاب کند.
- تنظیم زبان به‌صورت جداگانه برای هر کاربر ذخیره می‌شود.
- لینک دانلود مستقیم هم به‌صورت متن قابل کپی و هم دکمه بازکردن لینک نمایش داده می‌شود.


## زبان و ترجمه‌ها

تمام متن‌های قابل‌مشاهده ربات، شامل پیام‌ها، دکمه‌ها، خطاها، پیام‌های پیشرفت، پنل مدیریت، ابزار ZIP و آرشیو کانال، از فایل‌های JSON پوشه `bot/locales/` خوانده می‌شوند:

- `bot/locales/farsi.json` — متن‌های فارسی
- `bot/locales/english.json` — متن‌های انگلیسی

برای افزودن یا ویرایش متن‌ها، مقدار کلید متناظر را در هر دو فایل تغییر بده. کلیدها باید در هر دو فایل یکسان باشند. زبان هر کاربر جداگانه ذخیره می‌شود و از منوی اصلی قابل تغییر است.



## مینی‌اپ آپلود از گوشی

- مینی‌اپ از همان دامنه عمومی Railway در مسیر `/` و `/app` در دسترس است.
- دکمه «آپلود از گوشی» در منوی ربات، مینی‌اپ را داخل تلگرام باز می‌کند.
- احراز هویت با امضای Telegram Web App و توکن ربات انجام می‌شود؛ آپلود ناشناس پذیرفته نمی‌شود.
- فایل‌های مینی‌اپ در همان Volume و دیتابیس ربات ذخیره می‌شوند و در `/myfiles` نیز نمایش داده می‌شوند.
- سقف حجم، فرمت‌های مجاز، سقف تعداد فایل و زمان انقضا با تنظیمات فعلی ربات مشترک است.
- مسیر رابط کاربری: `bot/miniapp/index.html`؛ کد سرور و API در `bot/web.py` است.
- Railway دامنه عمومی را در `RAILWAY_PUBLIC_DOMAIN` قرار می‌دهد؛ نیازی به دامنه یا سرویس جداگانه نیست.

## ابزارهای پیشرفته و سهمیه حساب

- `/fileoptions TOKEN EXPIRY_SECONDS MAX_DOWNLOADS [PASSWORD]` برای تغییر تنظیمات لینک؛ صفر در زمان انقضا یعنی دائمی و صفر در تعداد دانلود یعنی نامحدود. برای حذف رمز، مقدار `-` را وارد کن.
- `/convert TOKEN jpg|png|webp|mp4|mp3` برای تبدیل فرمت‌های پشتیبانی‌شده.
- `/extractzip TOKEN` محتویات ZIP را با بررسی مسیرهای ناامن در یک ZIP جدید بسته‌بندی می‌کند.
- `/thumbnail TOKEN` برای ساخت تصویر بندانگشتی از ویدئو.
- `/setplan USER_ID STORAGE_GB FILE_MB FILE_COUNT` برای تعیین سهمیه اختصاصی کاربر.
- `/setcoupon CODE DISCOUNT_PERCENT [MAX_USES]` برای ساخت کد تخفیف.
- `/blockuser USER_ID [REASON]` و `/unblockuser USER_ID` برای مدیریت دسترسی.
- تأیید دستی درخواست اشتراک از پنل ادمین، پلن Premium پیش‌فرض را فعال می‌کند (۲۰ گیگابایت فضا، ۲ گیگابایت برای هر فایل و ۵۰۰ فایل).
- فایل‌های همسان با SHA-256 شناسایی می‌شوند و در صورت امکان با hard link روی Volume از ذخیره فیزیکی تکراری جلوگیری می‌شود؛ سهمیه هر کاربر همچنان بر اساس حجم منطقی فایل‌ها محاسبه می‌شود.

### محدودیت‌های باقی‌مانده
- پرداخت آنلاین هنوز پیاده‌سازی نشده است؛ درخواست اشتراک و بررسی آن دستی است. درصد کد تخفیف در درخواست ثبت و به ادمین نمایش داده می‌شود تا هنگام توافق/پرداخت دستی لحاظ شود.
- اسکن بدافزار فعلاً در این نسخه غیرفعال و از مسیر آپلود حذف شده است. بکاپ S3 برای فعال‌شدن به مقصد و کلیدهای آن در Railway Variables نیاز دارد.
- لینک‌های سفارشی دائمی Premium هنوز تکمیل نشده‌اند؛ داشبورد و فایل‌منیجر مینی‌اپ در این نسخه اضافه شده‌اند.
- تاریخچه فعالیت مدیر با دستور `/activity` و فیلتر `/activity USER_ID` قابل مشاهده است.

- `/invite` لینک دعوت اختصاصی می‌سازد؛ پس از اولین آپلود کاربر دعوت‌شده، ۱۰۰ مگابایت فضای اضافه به هر دو حساب داده می‌شود.
- `/report TOKEN REASON` برای گزارش لینک؛ ادمین گزارش‌ها را با `/reports` می‌بیند و با `/reportdone ID reviewed|rejected` بررسی می‌کند.

## بکاپ خارج از سرور

### بکاپ خودکار روی فضای ابری S3-compatible
بکاپ‌ها به‌صورت فایل فشرده شامل فایل‌های ذخیره‌شده و نسخه سازگار دیتابیس (SQLite backup یا PostgreSQL dump) به مقصدی خارج از Railway Volume ارسال می‌شوند. زمان‌بندی پیش‌فرض هر ۲۴ ساعت و نگهداری پیش‌فرض ۱۴ روز است.

در Railway Variables این مقادیر را تنظیم کن:
- `BACKUP_S3_BUCKET` — نام bucket مقصد (ضروری)
- `AWS_ACCESS_KEY_ID` و `AWS_SECRET_ACCESS_KEY` — کلیدهای دسترسی مقصد
- `AWS_REGION` — منطقه سرویس؛ برای بعضی سرویس‌ها اختیاری است
- `S3_ENDPOINT_URL` — آدرس endpoint برای سرویس‌های S3-compatible غیر AWS؛ برای AWS خالی بماند
- `BACKUP_INTERVAL_HOURS` — فاصله بکاپ‌ها بر حسب ساعت؛ پیش‌فرض ۲۴
- `BACKUP_RETENTION_DAYS` — مدت نگهداری نسخه‌ها؛ پیش‌فرض ۱۴ روز

برای اجرای دستی از دستور `/backupnow` و برای دیدن تاریخچه از `/backups` استفاده کن. هر دو فقط برای ادمین فعال‌اند. اگر `BACKUP_S3_BUCKET` تنظیم نشده باشد، بکاپ خودکار اجرا نمی‌شود. کلیدهای دسترسی را فقط در Variables ذخیره کن و در GitHub یا چت قرار نده.

- `/activity [USER_ID]` — مشاهده آخرین رویدادهای امنیتی و عملیاتی (فقط ادمین)

## داشبورد و فایل‌منیجر مینی‌اپ

مینی‌اپ در مسیر /app سه بخش دارد:
- آپلود: انتخاب چند فایل، نمایش پیشرفت، تعیین انقضا و سقف دانلود و تنظیم رمز با تأیید دوباره.
- فایل‌منیجر: جست‌وجو و فیلتر فایل‌ها، دریافت لینک، کپی توکن، تغییر نام، تغییر انقضا و سقف دانلود، تنظیم یا حذف رمز و حذف فایل.
- داشبورد: نمایش تعداد فایل‌ها، حجم مصرفی، تعداد دانلود، پلن و سهمیه، به‌همراه تفکیک فرمت‌ها.

رمز جدید باید حداقل ۱۰ و حداکثر ۱۲۸ نویسه باشد و حداقل یک حرف و یک عدد داشته باشد. رمزها با PBKDF2-HMAC-SHA256 و salt تصادفی ذخیره می‌شوند؛ هش رمز در API فایل‌منیجر به کاربر برگردانده نمی‌شود.

### نمایش توکن فایل
پس از آپلود در ربات یا مینی‌اپ، توکن فایل نمایش داده می‌شود. در دستور /fileinfo TOKEN نیز توکن و مشخصات فایل قابل مشاهده است.

### دسته‌بندی فیزیکی فایل‌ها
فایل‌ها در Volume به‌صورت خودکار بر اساس دسته و پسوند ذخیره می‌شوند:
- files/images/extension/
- files/videos/extension/
- files/audio/extension/
- files/documents/extension/
- files/archives/extension/
- files/applications/extension/
- files/fonts/extension/
- files/other/extension/

در اولین اجرای نسخه جدید، فایل‌های قدیمی از پوشه اصلی به مسیرهای جدید منتقل می‌شوند؛ اطلاعات و توکن فایل‌ها تغییر نمی‌کند.

### پنل فرمت‌ها و اطلاعات مدیریتی
در /admin، بخش فرمت‌ها دکمه‌های روشن/خاموش برای فرمت‌های رایج دارد و می‌توان همه فرمت‌ها را یکجا فعال کرد. دستورهای /users [QUERY] و /user USER_ID برای فهرست و جزئیات کاربران هستند. آمار کلی پنل شامل تعداد پروفایل‌ها، میانگین حجم فایل، پلن‌ها و فرمت‌های پرتکرار نیز هست.

اسکن ClamAV در حال حاضر حذف شده و فایل‌ها بدون اسکن بدافزار ذخیره می‌شوند.
