# نشر محرر الأزرار على Railway

## رابط المحرر

افتح مشروعك في Railway، ثم اختر خدمة البوت. من **Settings → Networking → Public Networking** انسخ الدومين العام المعروض. إذا لم يكن للخدمة دومين بعد، اضغط **Generate Domain** لإنشاء واحد. رابط المحرر هو:

```text
https://YOUR-RAILWAY-DOMAIN/button-editor
```

مثال: `https://your-service.up.railway.app/button-editor`. ويمكن أيضاً فتح الرابط من زر **محرر الأزرار** في لوحة الأدمن داخل البوت.

التطبيق يكتشف متغير Railway `RAILWAY_PUBLIC_DOMAIN` تلقائياً لاستخدامه في روابط لوحة الأدمن. وإذا أردت تثبيت الدومين صراحةً، أضف متغير البيئة `PUBLIC_APP_URL` بقيمة الجذر مثل `https://your-service.up.railway.app` من دون `/button-editor`.

## أسرار الدخول

من خدمة البوت في Railway افتح **Variables** وأضف:

- `BUTTON_EDITOR_PASSWORD`: كلمة مرور مستقلة قوية، 12 محرفاً على الأقل.
- `BUTTON_EDITOR_SESSION_SECRET`: قيمة عشوائية سرية طويلة، 32 محرفاً على الأقل.

استخدم رقم تيليغرام المدرج في `ADMIN_IDS` (أو `ADMIN_TELEGRAM_ID`) مع كلمة المرور عند تسجيل الدخول. لا تضع كلمة المرور أو مفتاح الجلسة في Git أو في ملفات المشروع. بعد حفظ المتغيرات، أعد نشر الخدمة إذا لم يبدأ Railway النشر تلقائياً.

## مرجع Railway

- [Public Networking](https://docs.railway.com/networking/public-networking)
- [Variables Reference](https://docs.railway.com/variables/reference)
