# ورود مشترک 30nA

ماژول مرکزی ورود مشترک و پنل انتخاب پروژه‌های 30nA.

## ثبت پروژه در محیط آزمایشی

این نسخه فهرست پروژه‌ها را در SQLite نگه می‌دارد. مسیر پایگاه را در یک پوشهٔ اختصاصی با دسترسی محدود انتخاب کنید.

```bash
workdir=$(mktemp -d)
python3 registry.py --db "$workdir/projects.sqlite3" init
python3 registry.py --db "$workdir/projects.sqlite3" register hybrid 'داشبورد Hybrid' https://hybrid.example.com
python3 registry.py --db "$workdir/projects.sqlite3" list
python3 registry.py --db "$workdir/projects.sqlite3" remove hybrid
python3 -m unittest -v
```

ثبت مجدد با همان شناسه، عنوان و URL تغییری ایجاد نمی‌کند. ثبت با مشخصات متفاوت خطا می‌دهد و رکورد قبلی را حفظ می‌کند. حذف به همان شناسه محدود است. SQLite نوشتن‌های هم‌زمان را سری می‌کند.

## وضعیت

این شاخه بخش ثبت پروژه‌ها را پوشش می‌دهد. نصب‌کنندهٔ Ubuntu، سرویس OIDC، پنل و اتصال Hybrid، HPR و Mansur مراحل بعدی هستند.
