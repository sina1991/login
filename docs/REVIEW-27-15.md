# 27-15 · نصب نامزد رابط Linux-MT5

این لایه فقط روی TEMP 27-11 شناخته‌شده با owner-controls نصب می‌شود. هیچ تغییر در Core، catalogue helper، حساب‌ها، مجوز broker یا درگاه احراز هویت نمی‌دهد. اگر پیش‌نیاز برآورده نیست، توقف کنید. وجود run فعال یا held مانع است. هیچ موتور یا معامله‌ای برای آزمون شروع نمی‌شود. مالک تنها شخص مجاز به اجرای نصب است.

از checkout دقیق Login، با SHA کامل نامزد Linux-MT5 و checkout کامل (نه shallow) در `/opt/linux-mt5/review-$SHA` که متعلق به root و بدون تغییر است:

```bash
clear
python3 -B review_27_15.py plan x.30na.top --sha "$SHA" &&
python3 -B review_27_15.py install x.30na.top --sha "$SHA"
printf '\a'; printf '\a'; printf '\a'
```

فقط سرویس داشبورد restart می‌شود؛ helper اصلی و لایهٔ TEMP موجود حفظ می‌شود. Projects در مرحلهٔ review تغییر نمی‌کند. مرورگر مالک: `/linux-mt5/2715-blue.html` و `/linux-mt5/2715-yellow.html` و `/linux-mt5/2715-blue-mobile.html` و `/linux-mt5/2715-yellow-mobile.html`. بررسی عدم دسترسی کاربران فاقد مجوز، نمودارها، مدیریت، فازها و smoke خواندنی را طبق مستند Linux-MT5 انجام دهید. هیچ فشار روی Start/Resume برای تست پذیرش انجام نشود.

پس از پذیرش مستقل نامزد توسط سینا و در نبود run فعال:

```bash
python3 -B review_27_15.py accept x.30na.top --sina-approved
```

Projects موجود به سه باکس با لینک‌های جدید دسکتاپ/موبایل و Open Account قبلی متصل می‌شود. سایر پروژه‌ها و logout حفظ می‌شوند. مسیر قبلی هنوز برای بازگشت در دسترس است؛ حذف نهایی اسلات قبلی نیازمند پذیرش و طراحی مهاجرت جداگانه است و این اسکریپت آن را حذف نمی‌کند.

بازگشت قبل از هر اقدامی روی TEMP:

```bash
clear
python3 -B review_27_15.py remove x.30na.top
printf '\a'; printf '\a'; printf '\a'
```

اگر درگاه، override، صفحه یا run تغییر کرده، برنامه متوقف می‌شود. فایل وضعیت را دستی پاک نکنید؛ ابتدا مالک وضعیت را بررسی کند. هیچ دفتر معاملاتی یا تنظیمات حساب در rollback بازنویسی نمی‌شود.
