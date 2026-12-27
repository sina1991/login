# 013 — اسلات مستقل داشبورد دسکتاپ

`review_013.py` همان installer برگشت‌پذیر 27-15 است با یک مسیر نامزد و یک کارت Projects. پس از remove لایهٔ review قبلی و checkout کامل SHA جدید Linux-MT5 به مسیر review-SHA، plan/install/accept را با این اسکریپت انجام دهید. accept فقط با تأیید مالک و نبود run فعال. دو کارت قدیمی Linux-MT5 در Projects و لینک تکراری Linux-MT5 در Other projects حذف می‌شوند؛ Open Account، سایر پروژه‌ها و logout حفظ می‌شوند. مسیرهای قبلی تا rollback محفوظ‌اند. مجوزها، Core و helper خصوصی تغییر نمی‌کنند.

برای بازگشت از این انتشار، `review_013.py remove x.30na.top` صفحات و سرویس TEMP 27-11 را برمی‌گرداند. سپس در صورت نیاز با installer قبلی و SHA قبلی نامزد را دوباره نصب کنید. فایل وضعیت را دستی تغییر ندهید. حساب‌ها و دفتر معاملات تغییر نمی‌کنند.

اگر دکمهٔ Add Broker غیرفعال است، ابتدا نشست مالک را با مقدار `account_management` در status و پاسخ /api/accounts بررسی کنید. دسترسی پروژه یا نمایش Balance به معنی مجوز ثبت حساب نیست. هیچ actor یا binding جدیدی جعل یا اعطا نمی‌شود.
