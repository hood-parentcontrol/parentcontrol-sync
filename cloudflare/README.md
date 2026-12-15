# ParentControl Sync Server — نسخة Cloudflare (مجانية دائماً)

نفس خادم المزامنة، لكن على Cloudflare Workers + قاعدة D1:
خطة مجانية دائمة بدون بطاقة، 100 ألف طلب يومياً، لا ينام أبداً،
والبيانات محفوظة في D1 فلا تُمسح عند إعادة النشر.

نفس API نسخة Python تماماً، فالتطبيق يعمل دون أي تغيير —
فقط ضع رابط `https://parentcontrol-sync.<حسابك>.workers.dev`
في الإعدادات → عنوان الخادم على الهاتفين.

## النشر من لوحة Cloudflare

1. حساب مجاني في dash.cloudflare.com (بدون بطاقة).
2. Storage & Databases → D1 → أنشئ قاعدة باسم `parentcontrol-sync-db`.
3. Workers & Pages → Create → Worker باسم `parentcontrol-sync`.
4. في إعدادات الـ Worker → Bindings: أضف ربط D1 باسم المتغير `DB`
   واختر القاعدة.
5. Edit code: الصق محتوى `worker.js` كاملاً ثم Deploy.
6. تحقق من `https://<رابطك>/health` — الجداول تُنشأ تلقائياً
   عند أول طلب.

اختُبر محلياً 2026-12-15 (17/17: صحة، تسجيل، ربط، أحداث،
أوامر حظر وتأكيدها، حالة، وحالات الخطأ).
