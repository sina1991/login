# نصب هماهنگ Linux-MT5 + 30nA در x.30na.top

مالک اجرا می‌کند. دامنه x.30na.top و A مورد انتظار 178.83.46.110 طبق اعلام مالک است؛ DNS، TLS و پروژه‌های روی میزبان هنوز تأیید نشده‌اند. تا بررسی هر دو سرور و موجودی HPR، تغییر DNS یا جابه‌جایی دامنه مجاز نیست. همه بلوک‌ها با root روی Ubuntu 24.04 amd64 اجرا می‌شوند. اگر خطایی رخ داد توقف کنید. مقادیر خصوصی و خروجی کامل nginx -T را در چت نفرستید.

## 1. بررسی فقط‌خواندنی قبل از نصب

```bash
. /etc/os-release
printf '%s %s\n' "$ID" "$VERSION_ID"
uname -m
ip -br address
getent ahostsv4 x.30na.top
getent ahostsv6 x.30na.top
ss -ltnp
for p in /etc/30na-login/local /var/lib/30na-login /etc/nginx/sites-enabled/30na-login-local /etc/linux-mt5 /home/linux-mt5; do
  if test -e "$p" || test -L "$p"; then echo "FOUND $p"; fi
done
if command -v nginx >/dev/null; then nginx -t; nginx -T 2>/dev/null | grep -E '^[[:space:]]*(server_name|listen|location)[[:space:]]'; fi
systemctl list-unit-files 'hpr*' 'linux-mt5*' 'nginx*' 'docker*'
```

از شبکه مستقل DNS عمومی و زنجیره HTTPS را بررسی کنید. اگر رکورد AAAA وجود دارد باید مقصد درست داشته باشد. گواهی معتبر برای دامنه و دسترسی پورت 80/443 و ACME لازم است. وجود سایت قبلی، wildcard، include یا reverse proxy خارج از این VPS باید پیش از نصب معلوم شود. اگر HPR روی سرور دیگری است، انتقال DNS بدون برنامه مهاجرت باعث قطع آن خواهد شد. هیچ رجیستری یا دیتای HPR به صورت خودکار مهاجرت نمی‌کند.

## 2. Linux-MT5 جدید

فقط روی میزبان بدون نصب MT5. نامزد اصلاح‌شده 2.3.0a1؛ قبل از نصب CI همان SHA را بررسی کنید. پذیرش عملیاتی کامل نیست. نصب، اجازه ارسال معامله نمی‌دهد.

```bash
(
  set -euo pipefail
  if id linux-mt5 &>/dev/null || test -e /etc/linux-mt5; then exit 2; fi
  sha=146e49858f90c0a1f90ff5e36f2036c3a6748c83
  f=$(mktemp)
  trap 'rm -f -- "$f"' EXIT
  curl -fsSL "https://raw.githubusercontent.com/sina1991/linux-mt5/$sha/install.sh" -o "$f"
  printf '%s  %s\n' cc57441aa8aedd80665debccfaa7cb5fad91561040c975f0e229c5f7385033de "$f" | sha256sum -c -
  bash "$f" --fresh "$sha"
)
```

برای میزبان نیمه‌تمام دقیق 82dd673 که مالک خطای TERMINAL_BUSY را گزارش کرده، [راهنمای تکمیل بررسی نهایی](https://github.com/sina1991/linux-mt5/blob/79a6afb18ae6e8a9b5091c05aa850db189e7cbd2/docs/FRESH-FINAL-VERIFICATION.md) را اجرا کنید. نصب مجدد ممنوع است. اگر MT5 قبلاً نصب شده، از coordinated deployment و شواهد مستقل طبق مستندات خود پروژه استفاده کنید؛ نصب خام انجام نشود.

## 3. Login جداگانه، checkout دقیق

SHA کامل Login از گزارش تحویل وارد شود. هیچ clone روی فایل موجود انجام نمی‌شود.

```bash
(
  set -euo pipefail
  read -rp 'Verified Login SHA: ' sha
  [[ $sha =~ ^[0-9a-f]{40}$ ]]
  src="/opt/30na-login/$sha"
  mkdir -p /opt/30na-login
  mkdir "$src"
  git -C "$src" init -q
  git -C "$src" fetch --depth 1 https://github.com/sina1991/login.git "$sha"
  git -C "$src" checkout --detach FETCH_HEAD
  test "$(git -C "$src" rev-parse HEAD)" = "$sha"
  test -z "$(git -C "$src" status --porcelain)"
)
```

### مسیر A فقط Login خام

پس از تأیید DNS، حفظ سرویس‌های قبلی و نبود تنظیم Login یا سایت همنام، به checkout بالا بروید. از نصب‌کننده موجود استفاده کنید. اگر Login موجود است این فرمان را اجرا نکنید.

```bash
(
  set -euo pipefail
  test ! -e /etc/30na-login
  test ! -e /var/lib/30na-login
  test ! -e /etc/nginx/sites-available/30na-login-local
  if command -v nginx >/dev/null; then nginx -T >/dev/null; fi
  bash install.sh x.30na.top
)
```

در نصب خام، درصدهای مرحله‌ای و خروجی واقعی Certbot و Docker نمایش داده می‌شوند. پس از شروع کانتینرها، آزمون realm دقیق با issuer عمومی تا ۱۲۰ تلاش با فاصله ۵ ثانیه و timeout سه ثانیه برای هر درخواست انجام می‌شود (حداکثر حدود ۱۶ دقیقه). تغییر داده یا restart اجباری در این انتظار وجود ندارد. اگر timeout رخ دهد، وضعیت کانتینرها گزارش می‌شود و تنظیمات و volume حفظ می‌شوند. روی VPS مالک، نسخه قبلی پس از شروع Keycloak با timeout مواجه شد؛ در بررسی بعدی کانتینر running و OOM=false و Restart=0 بود ولی HTTP 000 بازگشت. علت قطعی هنوز معلوم نیست. اجرای دوباره روی نصب ناقص فقط پس از تطبیق دامنه/مالک/تنظیمات و بررسی نبود پروژه‌های دیگر انجام شود؛ volume و Credential حذف نشوند.

رمز موقت در فایل root-only اولیه ذخیره می‌شود. در صفحه ورود تغییر رمز انجام شود. قبول شرایط ACME و اجرا مسئولیت مالک است. اگر Nginx یا دامنه قبلاً برای پروژه دیگری پیکربندی شده، مسیر A مجاز نیست.

### مسیر B Login موجود یا حاصل مسیر A

هر دو مسیر از اینجا یکی هستند. به مالکیت و تنظیمات واقعی Login توجه کنید. محتوای فایل proxy.env را چاپ نکنید.

```bash
grep -qx 'OAUTH2_PROXY_SET_XAUTHREQUEST=true' /etc/30na-login/local/proxy.env
curl -fsS --resolve x.30na.top:443:127.0.0.1 https://x.30na.top/id/realms/30na/.well-known/openid-configuration |
  python3 -c 'import json,sys; assert json.load(sys.stdin)["issuer"]=="https://x.30na.top/id/realms/30na"'
curl -sS -o /dev/null -w '%{http_code}\n' --resolve x.30na.top:443:127.0.0.1 https://x.30na.top/projects/
```

پاسخ portal بدون نشست باید 302 باشد. هویت یکتای مالک را از OAuth2 Proxy و ارائه‌دهنده واقعی تأیید کنید. مستند linux-mt5.md بخش‌های ۱ و ۲ برای فایل مالک و واحد socket/service الزامی هستند. ایمیل یا ID بدون تأیید را وارد نکنید. اگر نصب واحد قبلی موجود است، پیش از overwrite آن را بررسی کنید. نسخه خواندنی باقی می‌ماند.

## 4. برنامه افزایشی

پیش‌نیاز: Login استاندارد، Nginx www-data، socket خصوصی، نسخه درست MT5، تأیید پیکربندی کامل nginx -T (از جمله includeها)، مسیرهای سفارشی و HPR. در checkout Login قرار بگیرید.

```bash
(
  set -euo pipefail
  umask 077
  plan="/var/backups/30na-mt5-$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p /var/backups
  python3 -B mt5_gateway_plan.py --domain x.30na.top \
    --site /etc/nginx/sites-available/30na-login-local \
    --portal /var/lib/30na-login/web/projects.html \
    --db /var/lib/30na-login/projects.sqlite3 --output "$plan"
  echo "$plan"
  diff -u "$plan/site.before" "$plan/site.after" || test "$?" -eq 1
  diff -u "$plan/portal.before" "$plan/portal.after" || test "$?" -eq 1
)
```

فقط مسیر MT5 و alias /login در صورت نیاز افزوده می‌شوند. طرح تولیدی عمداً تنظیمات اصلی را بازتولید نمی‌کند. اگر gateway یا portal متفاوت است، برنامه رد می‌شود و نیاز به بررسی هدفمند دارد. پیش از اجرا مسیرهای HPR و پروژه‌های ثبت‌شده را از شبکه و با نشست مالک بررسی کنید و نتیجه را ثبت کنید. ابتدا از SQLite با API backup و سایت/portal قبلی کپی محافظت‌شده بگیرید. تنظیمات جدید یا حذف رکورد پروژه در بازه تغییر انجام نشود.

## 5. اعمال پس از تأیید diff توسط مالک

از checkout Login اجرا کنید. فایل اصلی با cmp بررسی می‌شود تا اگر بعد از طرح تغییر کرده نصب انجام نشود. backup در همان plan باقی می‌ماند. Nginx قبل از reload و بعد از بازگشت بررسی می‌شود.

```bash
(
  set -Eeuo pipefail
  read -rp 'Approved plan path: ' plan
  site=/etc/nginx/sites-available/30na-login-local
  portal=/var/lib/30na-login/web/projects.html
  db=/var/lib/30na-login/projects.sqlite3
  exec 9>/run/lock/30na-login-install.lock
  flock 9
  test -d "$plan" && test "$(stat -c '%u:%a' "$plan")" = 0:700
  test -f "$site" && test ! -L "$site"
  test -f "$portal" && test ! -L "$portal"
  cmp -s "$site" "$plan/site.before"
  cmp -s "$portal" "$plan/portal.before"
  nginx -t
  systemctl is-active --quiet linux-mt5-dashboard.socket
  python3 - "$db" "$plan" <<'PY'
import sqlite3, sys
from pathlib import Path
p = Path(sys.argv[2]) / "registry.before.sqlite3"
assert not p.exists()
with sqlite3.connect(Path(sys.argv[1]).as_uri() + '?mode=ro', uri=True) as src:
    assert not src.execute("SELECT 1 FROM projects WHERE project_id='linux-mt5' OR url='https://x.30na.top/linux-mt5/'").fetchone()
    with sqlite3.connect(p) as dst:
        src.backup(dst)
p.chmod(0o600)
PY
  restore_files() {
    install -m 0644 "$plan/site.before" "$site"
    install -m 0644 "$plan/portal.before" "$portal"
    nginx -t && systemctl reload nginx
  }
  trap 'restore_files' ERR
  install -m 0644 "$plan/site.after" "$site"
  nginx -t
  systemctl reload nginx
  url=https://x.30na.top/linux-mt5/
  for route in "$url" "${url}api/status"; do
    code=$(curl -sS --max-time 10 --resolve x.30na.top:443:127.0.0.1 -H 'X-MT5-Subject: untrusted' -o /dev/null -w '%{http_code}' "$route")
    test "$code" = 302
  done
  install -m 0644 "$plan/portal.after" "$portal"
  python3 registry.py --db "$db" register linux-mt5 Linux-MT5 "$url"
  trap - ERR
)
```

پاسخ 302 فقط رد نشست ناشناس را ثابت می‌کند. سپس در مرورگر مالک وارد شوید، صفحه، assetها و API را بررسی کنید. از حساب دیگری با نشست معتبر باید 403 دریافت شود. POST هرگز مجاز نیست. HPR و دیگر مسیرها را قبل و بعد مقایسه کنید. دسترسی مستقیم از بیرون به 4180/4181 و 8765 و socket مجاز نیست. برای logout واقعی به سیاست جاری Login/Keycloak مراجعه کنید؛ صرف رفتن به /login خروج از نشست نیست.

## 6. بازگشت

فقط تغییرات همین طرح را بازگردانید. اگر سایت یا portal بعداً تغییر کرده‌اند، بازگشت خودکار مجاز نیست. فایل SQLite backup فقط شاهد/بازیابی بررسی‌شده است؛ جایگزین کل DB نشود.

```bash
(
  set -Eeuo pipefail
  read -rp 'Applied plan path: ' plan
  site=/etc/nginx/sites-available/30na-login-local
  portal=/var/lib/30na-login/web/projects.html
  db=/var/lib/30na-login/projects.sqlite3
  exec 9>/run/lock/30na-login-install.lock
  flock 9
  cmp -s "$site" "$plan/site.after"
  cmp -s "$portal" "$plan/portal.after"
  nginx -t
  trap 'install -m 0644 "$plan/site.after" "$site"; install -m 0644 "$plan/portal.after" "$portal"; nginx -t && systemctl reload nginx' ERR
  install -m 0644 "$plan/site.before" "$site"
  nginx -t
  systemctl reload nginx
  install -m 0644 "$plan/portal.before" "$portal"
  python3 - "$db" <<'PY'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    db.execute("BEGIN IMMEDIATE")
    row=db.execute("SELECT title,url FROM projects WHERE project_id='linux-mt5'").fetchone()
    if row != ("Linux-MT5", "https://x.30na.top/linux-mt5/"):
        raise SystemExit("Registry changed; inspect manually.")
    db.execute("DELETE FROM projects WHERE project_id='linux-mt5'")
PY
  trap - ERR
  systemctl disable --now linux-mt5-dashboard.socket
  systemctl stop linux-mt5-dashboard.service
)
```

حساب‌ها، ترمینال‌ها، Docker Login، HPR، DNS، گواهی و داده‌ها باقی می‌مانند. CLI محلی مستقل با mt5-dashboard --port 8765 از نشست linux-mt5 و SSH forwarding همچنان قابل استفاده است. روی هیچ حساب تمرینی یا واقعی سفارش ارسال نمی‌شود.
