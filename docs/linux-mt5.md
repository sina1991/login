# Linux-MT5 در ورود مشترک 30nA

شاخه develop/linux-mt5 از feat/hpr-workflow-projects با مبنای 92f1247 ساخته شده است. ثبت EURUSD Test از f3d9361 نیز در آن ادغام شده است. main فقط معرفی پروژه است. نسخه نصب‌شده سرور قبلی بدون مشاهده فایل‌های آن معلوم نیست.

این اتصال مخصوص Linux-MT5 شاخه develop/v2.3 از 2.3.0a1 است. نسخه 2.2.0 گزینه shared-login ندارد. پیش‌نیازها شامل ورود HTTPS فعال همین پروژه، OAuth2 Proxy با SET_XAUTHREQUEST=true، Nginx با کاربر www-data و نصب هر دو سرویس روی یک میزبان هستند. داشبورد دامنهٔ مشترک برای مشاهده توسط مالک، مدیر کل و کاربران دارای مجوز پروژه در دسترس است. سایر پروژه‌های همان دامنه باید مورد اعتماد باشند چون مبدأ وب یکسان دارند.

۱. مقدار واقعی X-Auth-Request-User مربوط به هویت احرازشده مالک را از تنظیمات معتبر ارائه‌دهنده تعیین کنید. با حساب مالک به `/user-management/` وارد شوید و مقدار «شناسهٔ نشست مالک برای اتصال داشبورد» را از همان صفحه بردارید. این مقدار مستقیماً از پاسخ OAuth2 Proxy می‌آید. ایمیل یا نام نمایشی را حدس نزنید. در فایل root-only زیر فقط یک خط MT5_LOGIN_SUBJECT= با مقدار دقیق و یکتای مالک ثبت کنید. نبود این مقدار یا عدم تطابق باید دسترسی را مسدود کند.

```bash
install -m 0600 -o root -g root /dev/null /etc/30na-login/mt5-owner.env.new
nano /etc/30na-login/mt5-owner.env.new
```

۲. فقط برای نصب تازه پس از کنترل مقدار، از ریشه مخزن Login اجرا کنید.

```bash
(
  set -eu
  test ! -e /etc/30na-login/mt5-owner.env
  grep -q '^MT5_LOGIN_SUBJECT=.' /etc/30na-login/mt5-owner.env.new
  mv /etc/30na-login/mt5-owner.env.new /etc/30na-login/mt5-owner.env
  install -m 0644 deployment/linux-mt5-dashboard.{service,socket} /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --now linux-mt5-dashboard.socket
)
```

۳. پیش از تغییر از پایگاه SQLite و تنظیمات سایت و portal پشتیبان بگیرید. دامنه فعلی را بدون scheme وارد کنید. ابتدا خروجی را در مسیر موقت بسازید. گزینه research فقط در نصب دارای آن فعال می‌شود.

```bash
(
  set -eu
  read -rp 'Login domain: ' domain
  db=/var/lib/30na-login/projects.sqlite3
  tmp=$(mktemp -d)
  args=()
  if test -f /etc/30na-login/local/hpr-research; then args+=(--research); fi
  python3 registry.py --db "$db" register linux-mt5 Linux-MT5 "https://$domain/linux-mt5/"
  python3 gateway.py --db "$db" --domain "$domain" --local-issuer "${args[@]}" --output "$tmp/rendered"
  echo "$tmp/rendered"
)
```

۴. در مسیر خروجی، locationهای linux-mt5 را با حفظ مسیرهای سفارشی و بلوک HTTP فعلی در سرور HTTPS متناظر ادغام کنید. فایل projects.html را پس از تطبیق کارت‌های موجود در /var/lib/30na-login/web منتشر کنید. در تغییر نصب قبلی از بازنویسی کل سایت جلوگیری کنید.

```bash
nginx -t && systemctl reload nginx
```

۵. خروج از نشست، ورود مالک و ورود کاربر دیگر را برای صفحه، assetها و API بررسی کنید. بدون نشست ورود لازم است. کاربر بدون مجوز حتی با هدر ارسالی مرورگر باید 403 بگیرد. پس از اعطا و سپس لغو مجوز Linux-MT5 در مدیریت کاربران، همان نشست را برای صفحه و API بررسی کنید. مالک باید صفحه و API را ببیند و POST مسدود بماند. بررسی کنید که مسیرهای HPR بدون تغییر کار می‌کنند. فرآیند Gateway باید روی socket خصوصی فعال شود. دسترسی‌هایی مثل sudo و نوشتن تنظیمات در این سرویس عمداً فعال نیستند و بعضی داده‌های مدیریتی می‌توانند ناموجود باشند.

برای بازگشت ابتدا سایت و portal قبلی را بازگردانید، nginx -t و reload را انجام دهید و فقط ثبت جدید linux-mt5 را از registry حذف کنید. سپس socket و service این داشبورد را متوقف و socket را disable کنید. اطلاعات حساب و پروژه‌های قبلی را حذف نکنید.

## نصب دامنه x.30na.top با حفظ پروژه‌های قبلی

راهنمای اجرایی جدید [DEPLOY-MT5](DEPLOY-MT5.md) جایگزین مراحل دستی بازتولید gateway بالا برای نصب موجود است. مسیر تازه و مسیر موجود جدا هستند. هیچ تنظیم DNS یا روی سرور از طریق GitHub اعمال نمی‌شود.
