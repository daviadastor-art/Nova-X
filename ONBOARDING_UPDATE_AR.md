# تحديث رحلة المستخدم الجديد

الترتيب الجديد: **كابتشا بالصورة ← اشتراك إجباري ← الشروط ← إنشاء حساب iChancy**

## الملفات
- `telegram_bot/captcha_image.py` (جديد): مولّد صور الكابتشا (كود أو معادلة) بتصميم داكن/ذهبي.
- `telegram_bot/captcha_ui.py` (جديد): إرسال/تحديث صورة الكابتشا والانتقال للخطوة التالية.
- `telegram_bot/handlers/onboarding.py` (جديد): كرت «خطوتك الأخيرة» وإنشاء الحساب (أوافق / تغيير البيانات).
- `telegram_bot/middlewares/captcha.py`: منطق الكابتشا (٣ محاولات بالدقيقة، صلاحية ٥ دقائق).
- `telegram_bot/middlewares/terms_check.py`: ترتيب البوابات الجديد.
- `telegram_bot/handlers/start.py`, `menu.py`, `main.py`, `keyboards/inline.py`: ربط التدفق الجديد.
- `assets/fonts/DejaVuSans-Bold.ttf`: خط الكابتشا (مرخّص للتوزيع، الرخصة بجانبه).
- `requirements.txt`: إضافة `Pillow`.

## ملاحظات تشغيل
- لا حاجة لمتغيرات بيئة جديدة.
- الحالة (الكابتشا وبيانات الكرت المؤقتة) بذاكرة البوت: عند إعادة التشغيل يعيد المستخدم الخطوة الحالية فقط.
