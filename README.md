# ParentControl Sync Server — مجاني وبسيط

خادم مزامنة خفيف يربط هاتف الأب بهاتف الطفل: جهاز الطفل يرسل الأحداث
(إشعارات، موقع، تطبيقات)، والأب يرسل أوامر (حظر/فك حظر)، والتطبيق يسأل
الخادم كل 30 ثانية (polling).

لا يحتاج أي اشتراك مدفوع، ولا مكتبات خارجية — Python 3 فقط (stdlib).

## التشغيل محلياً (للتجربة)

```bash
cd sync-server
python3 server.py
# يعمل على http://127.0.0.1:8000
curl http://127.0.0.1:8000/health
```

في التطبيق: الإعدادات → عنوان الخادم.
- على المحاكي: `http://10.0.2.2:8000`
- على نفس شبكة Wi-Fi: `http://<IP-الكمبيوتر>:8000`
- بعد النشر: `https://<اسم-خدمتك>.onrender.com`

## النشر مجاناً على Render (الخيار الموصى به)

1. ارفع مجلد `sync-server` إلى مستودع GitHub خاص بك.
2. في render.com أنشئ حساباً مجانياً → New → Web Service → اختر المستودع.
3. الإعدادات:
   - Runtime: Python 3
   - Build Command: (اتركه فارغاً — لا توجد تبعيات)
   - Start Command: `python3 server.py`
   - Instance Type: Free
4. انسخ رابط الخدمة، مثلاً `https://parentcontrol-sync.onrender.com`
   وضعه في التطبيق في حقل عنوان الخادم.

ملاحظة: الخطة المجانية في Render تنام بعد عدم الاستخدام، وأول طلب بعد
النوم قد يتأخر 30-60 ثانية. هذا مقبول لمزامنة كل 30 ثانية، لأن التطبيق
يعيد المحاولة تلقائياً.

بدائل مجانية أخرى بنفس ملف server.py: Railway (خطة تجريبية)،
Fly.io (خطة مجانية محدودة)، أو أي خادم VPS لديك — الأمر واحد:
`python3 server.py` مع متغير `PORT`.

## نقاط API

- `GET /health` → `{"ok":true}`
- `POST /api/register` `{"role":"father","device_name":"..."}` → `{"device_id","link_code"}`
- `POST /api/link` `{"link_code":"123456"}` → يربط جهاز طفل برمز أب
- `POST /api/events` `{"link_code","type","app","sender","text","lat","lng"}`
- `GET /api/events?link_code=...&since_id=0`
- `POST /api/commands` `{"link_code","action":"block|unblock","target":"...","kind":"app|site"}`
- `GET /api/commands?link_code=...` → الأوامر المعلقة
- `POST /api/commands/<id>/ack`
- `GET /api/status?link_code=...`

## الخصوصية

البيانات محفوظة في ملف `sync.db` (SQLite) على الخادم نفسه، ولا تُرسل
لأي طرف ثالث. لحذف كل البيانات احذف الملف وأعد تشغيل الخادم.
للاستخدام العائلي فقط، وعلى أجهزة تملكها.
