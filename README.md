# ورود مشترک 30nA

[نصب تعاملی با کاربر واحد mt5-linux و انتخاب پروژه‌ها](docs/PROJECTS-FA.md)

[راهنمای کاربران، اسلات‌ها و اتصال پروژه‌ها](docs/PROJECTS-FA.md)

**Cold-start progress:** the installer displays milestones and bounded Keycloak realm readiness attempts. The exact issuer must match before the portal is published; on timeout the database and credentials are retained. See [Linux-MT5 deployment](docs/DEPLOY-MT5.md).

[راهنمای اتصال Linux-MT5](docs/linux-mt5.md) · شاخه یکپارچه develop/linux-mt5
## نصب آزمایشی ارائه‌دهندهٔ محلی

[راهنمای نصب Keycloak، HTTPS و HPR روی Ubuntu](docs/local-install-fa.md) را ببینید.
بخش زیر روش استفاده از ارائه‌دهندهٔ OIDC موجود را توضیح می‌دهد.

این پیش‌نمایش، یک ورودی HTTPS برای پنل پروژه‌ها و HPR می‌سازد. OAuth2 Proxy
ورود را به یک ارائه‌دهندهٔ OpenID Connect موجود مانند Keycloak واگذار
می‌کند. Nginx قبل از نمایش پنل، صفحهٔ HPR یا پاسخ API نشست را بررسی
می‌کند. HPR روی `127.0.0.1:18080` اجرا می‌شود.

## پیش‌نیازهای محیط آزمایشی

- Ubuntu با systemd، Python 3 و Nginx دارای `http_auth_request_module`.
- OAuth2 Proxy از انتشار رسمی، با نسخه و checksum بررسی‌شده، در
  `/usr/local/bin/oauth2-proxy`.
- یک ارائه‌دهندهٔ OIDC در دسترس با HTTPS و client محرمانهٔ
  Authorization Code و PKCE از نوع S256. callback را دقیقاً
  `https://<domain>/oauth2/callback` ثبت کنید. دسترسی client را به
  کاربران مجاز پنل و HPR محدود کنید.
- DNS دامنه و گواهی معتبر Let’s Encrypt برای همان دامنه. نمونهٔ این
  راهنما `x.30na.top` است. گواهی باید در مسیر استاندارد
  `/etc/letsencrypt/live/<domain>/` موجود باشد.
- این نمونه یک virtual host مجزا می‌سازد. اگر دامنه از قبل در Nginx
  تعریف شده، قبل از فعال‌سازی، مسیرها را در تنظیمات همان میزبان بازبینی
  کنید تا دو server block برای یک hostname فعال نشود.

## ۱. تنظیم OAuth2 Proxy

فایل تنظیمات را بدون درج مقادیر محرمانه در Git ایجاد کنید.

```bash
sudo install -d -m 0700 /etc/30na-login
sudo test -e /etc/30na-login/oauth2-proxy.env ||
  sudo install -m 0600 /dev/null /etc/30na-login/oauth2-proxy.env
sudoedit /etc/30na-login/oauth2-proxy.env
```

این متغیرها را با داده‌های واقعی محیط پر کنید. برای cookie secret می‌توانید
از `openssl rand -base64 32` روی همان میزبان استفاده کنید.

```ini
OAUTH2_PROXY_OIDC_ISSUER_URL=https://id.example.org/realms/30na
OAUTH2_PROXY_CLIENT_ID=30na-gateway
OAUTH2_PROXY_CLIENT_SECRET=REPLACE_LOCALLY
OAUTH2_PROXY_COOKIE_SECRET=REPLACE_LOCALLY
OAUTH2_PROXY_REDIRECT_URL=https://x.30na.top/oauth2/callback
OAUTH2_PROXY_EMAIL_DOMAINS=example.org
```

دامنهٔ ایمیل مختص حساب‌های مجاز را وارد کنید. کنترل دقیق گروه یا دسترسی
کاربران به client را در ارائه‌دهنده اعمال کنید. در این پیش‌نمایش هر
حساب مجاز در gateway به پنل و API خواندنی HPR دسترسی دارد.

## ۲. ثبت HPR و ساخت پیکربندی

از ریشهٔ checkout بازبینی‌شده اجرا کنید. در محیط آزمایشی می‌توانید نام
دامنه را به دامنهٔ دارای DNS و TLS خود تغییر دهید.

```bash
domain=x.30na.top
sudo install -d -m 0700 /var/lib/30na-login
sudo python3 registry.py --db /var/lib/30na-login/projects.sqlite3 init
sudo python3 registry.py --db /var/lib/30na-login/projects.sqlite3 register hpr HPR "https://$domain/hpr/"

build_dir=$(mktemp -d)
sudo python3 gateway.py --domain "$domain" --db /var/lib/30na-login/projects.sqlite3 --output "$build_dir/site"
sudo install -d -m 0755 /var/lib/30na-login/web
sudo chmod 0711 /var/lib/30na-login
sudo chmod 0600 /var/lib/30na-login/projects.sqlite3
sudo install -m 0644 "$build_dir/site/"*.html /var/lib/30na-login/web/
sudo install -m 0644 deployment/30na-oauth2-proxy.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now 30na-oauth2-proxy
sudo install -m 0644 "$build_dir/site/nginx.conf" /etc/nginx/sites-available/30na-login
sudo ln -sfn /etc/nginx/sites-available/30na-login /etc/nginx/sites-enabled/30na-login
sudo nginx -t && sudo systemctl reload nginx
```

برای تغییر فهرست، پس از ثبت یا حذف، فایل‌های خروجی را دوباره بسازید.
حذف رکورد `hpr` در رندر بعدی مسیرهای HPR را از پیکربندی حذف می‌کند.

## ۳. آزمون مرورگر و API

1. در پنجرهٔ خصوصی، `https://x.30na.top/projects/` را باز کنید. انتظار
   می‌رود به ارائه‌دهندهٔ ورود منتقل شوید.
2. با حساب مجاز وارد شوید و روی HPR کلیک کنید. صفحه باید قیمت را نمایش دهد
   و درخواست رمز دیگری نداشته باشد.
3. از نشست خارج از مرورگر، `curl -s -o /dev/null -w '%{http_code}\n'
   https://x.30na.top/hpr/api/v1/price` را اجرا کنید. انتظار `401` است.
4. هنگام توقف OAuth2 Proxy، API باید خطا بدهد و داده ارسال نشود.

## بازگشت

در صورت خطا، symlink همین سایت را از sites-enabled بردارید، سپس
`sudo nginx -t && sudo systemctl reload nginx` را اجرا کنید. سرویس gateway
را با `sudo systemctl disable --now 30na-oauth2-proxy` متوقف کنید. پایگاه
HPR، ثبت پروژه‌ها و حساب‌های ارائه‌دهنده باقی می‌مانند.

مسیر نصب محلی Keycloak و HTTPS در راهنمای بالا آمده است. اتصال Hybrid و Mansur با client مستقل و آزمون پذیرش روی Ubuntu تمیز هنوز تکمیل نشده‌اند.

### Research Pipeline در صفحهٔ Projects

کارت **HPR Historical Data** لینک مستقیم ده داشبورد پژوهش را به ترتیب
مرحله ۲ تا ۱۱ نشان می‌دهد. برای درگاه موجود که مسیر
`/hpr-historical-data/` را ثبت کرده، از checkout همین شاخه اجرا کنید.

```bash
sudo bash scripts/refresh-hpr-projects.sh
```

این فرمان صفحهٔ ثابت Projects را اتمیک به‌روز می‌کند و مسیر نسخهٔ پشتیبان
خصوصی را چاپ می‌کند. در صورت بازگشت، نسخهٔ پشتیبان را با mode 0644 از
طریق فایل موقت در همان پوشه به `/var/lib/30na-login/web/projects.html`
برگردانید. مراحل به‌روزرسانی سرویس HPR و آزمون نشست در
مستند مرحله ۱۲ مخزن HPR آمده‌اند.
