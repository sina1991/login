# نصب آزمایشی ورود مشترک و HPR روی Ubuntu 24.04

این نصب‌کننده یک نمونهٔ محلی Keycloak، PostgreSQL و OAuth2 Proxy را با
imageهای قفل‌شده به digest اجرا می‌کند. Keycloak و OAuth2 Proxy روی
loopback قرار می‌گیرند. Nginx گواهی Let’s Encrypt را با HTTP-01 می‌گیرد.
رکوردهای DNS باید به میزبان برسند و TCP 80 و 443 باید قابل دسترسی باشند.
اگر دامنه از قبل virtual host دارد، نصب‌کننده برای جلوگیری از تداخل
متوقف می‌شود. از یک میزبان آزمایشی جدا استفاده کنید.

## نصب از checkout بازبینی‌شده

با نسخهٔ مشخص شاخهٔ پیش‌نمایش، از ریشهٔ مخزن اجرا کنید. به‌جای ایمیل‌های
نمونه، ایمیل مدیریت گواهی و ایمیل حساب اولیه را وارد کنید.

```bash
sudo bash install.sh x.30na.top acme@example.org operator@example.org
```

برای افزودن HPR، ابتدا [نسخهٔ systemd HPR](https://github.com/sina1991/hpr/blob/75380241c43f89e8acb715bccd5a4bb55e707a82/docs/install-ubuntu-fa.md)
را اجرا کنید. بعد همان دستور را با همان ایمیل‌ها و گزینهٔ `--hpr` تکرار
کنید. نصب‌کننده سلامت HPR را روی `127.0.0.1:18080` بررسی می‌کند.

```bash
sudo bash install.sh x.30na.top acme@example.org operator@example.org --hpr
```

## ورود و بررسی

1. در مرورگر به `https://x.30na.top/projects/` بروید.
2. روی میزبان، با `sudo less /etc/30na-login/local/initial-account`
   نام کاربری و گذرواژهٔ موقت را به‌صورت خصوصی ببینید. در اولین ورود
   Keycloak تغییر گذرواژه را درخواست می‌کند.
3. کارت HPR را انتخاب کنید. صفحهٔ قیمت باید با همان نشست باز شود.
4. بدون کوکی، پاسخ API باید `401` باشد.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://x.30na.top/hpr/api/v1/price
sudo docker compose --project-name 30na-login --project-directory /etc/30na-login/local ps
```

حساب اولیه و داده‌ها با اجرای مجدد حفظ می‌شوند. restart کانتینرها با
Docker انجام می‌شود. آزمون واقعی مرورگر و reboot روی Ubuntu جدا هنوز
باید ثبت شود. این مسیر برای HPR از client مشترک درگاه استفاده می‌کند.
اتصال برنامه‌های دارای نقش با client و نگاشت مستقل در این نسخه پیاده نشده است.

## توقف و بازگشت

لینک این سایت را غیرفعال کنید و کانتینرها را بدون حذف volume متوقف کنید.

```bash
sudo unlink /etc/nginx/sites-enabled/30na-login-local
sudo nginx -t && sudo systemctl reload nginx
sudo docker compose --project-name 30na-login --project-directory /etc/30na-login/local stop
```

برای پشتیبان‌گیری، پایگاه PostgreSQL، فایل‌های محافظت‌شدهٔ
`/etc/30na-login/local` و فهرست SQLite در `/var/lib/30na-login` را
حفظ کنید. از `docker compose down -v` برای توقف عادی استفاده نکنید.

## نصب بدون دریافت ایمیل

برای نصب تازه بدون ورود ایمیل، فقط دامنه را به نصب‌کننده بدهید.
حساب اولیه به‌صورت محلی با شناسهٔ `operator@x.30na.top` ساخته می‌شود.
این شناسه به صندوق ایمیل نیاز ندارد. اطلاعات اولیه در همان فایل محافظت‌شدهٔ
بخش «ورود و بررسی» نگه داشته می‌شود. Certbot ثبت حساب را بدون ایمیل
تماس انجام می‌دهد و تمدید همچنان از طریق `certbot.timer` انجام می‌شود.

```bash
sudo bash install.sh x.30na.top --hpr
```

برای نصب موجود که با حساب اولیهٔ دیگری تنظیم شده، اجرای مجدد باید با
همان تنظیمات اولیه باشد.

## داشبورد کامل HPR و بک‌تست

اگر داشبورد شاخهٔ `develop/v1.0.1` روی `127.0.0.1:8766` اجرا می‌شود،
همان نصب‌کننده را با `--hpr-research` به‌جای `--hpr` اجرا کنید.
کارت HPR داشبورد کامل را باز می‌کند. مسیرهای `/research/` و `/watch`
نیز به نشست فعال نیاز دارند. API قیمت فعلی در `/hpr/api/v1/` باقی می‌ماند.

### کارت راهنمای کندلی HPR

پس از نصب نسخهٔ دارای راهنمای کامل روی HPR Test، از checkout همین
مخزن روی سرور با حساب root اجرا کنید:

```bash
bash scripts/install-strategy-guide-card.sh
```

کارت «راهنمای کندلی HPR» کنار HPR Test از همان مسیر دارای احراز
هویت باز می‌شود. نصب‌کنندهٔ کارت تنها HTML صفحهٔ پروژه‌ها را تغییر
می‌دهد و نیازی به بازخوانی Nginx یا راه‌اندازی دوبارهٔ درگاه ندارد.

### HPR Historical Data

ابتدا سرویس مستقل HPR Historical Data را روی `127.0.0.1:8769` نصب کنید. سپس با همان دامنه و حساب اپراتور ثبت‌شده، گزینهٔ `--hpr-historical-data` را در نصب‌کننده اجرا کنید. کارت جدید در صفحهٔ Projects و مسیر `/hpr-historical-data/` در دسترس کاربران واردشده خواهد بود. مسیرهای دریافت داده، آپلود CSV و بک‌تست نیز پشت همان احراز هویت هستند.
