# 🚀 نشر G-TECH Backend على Render.com (مجاني 100%)

## المتطلبات
- حساب على https://render.com (مجاني)
- حساب GitHub لرفع الكود

---

## الخطوة 1: رفع الكود على GitHub

```bash
cd gtech_backend
git init
git add .
git commit -m "G-TECH Backend v2.1"
git branch -M main
git remote add origin https://github.com/USERNAME/gtech-backend.git
git push -u origin main
```

---

## الخطوة 2: إنشاء PostgreSQL على Render

1. اذهب إلى https://render.com/dashboard
2. اضغط **New → PostgreSQL**
3. اختر:
   - Name: `gtech-db`
   - Plan: **Free**
4. انسخ **Internal Database URL** (ستحتاجها)

---

## الخطوة 3: إنشاء Web Service

1. اضغط **New → Web Service**
2. اربط بـ GitHub repo
3. إعدادات:
   - **Name**: `gtech-api`
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Plan**: Free

---

## الخطوة 4: Environment Variables على Render

في تبويب **Environment** أضف:

| المتغير | القيمة |
|---------|--------|
| `DATABASE_URL` | الـ URL من الخطوة 2 (غيّر `postgresql://` إلى `postgresql+asyncpg://`) |
| `SECRET_KEY` | 64 حرف عشوائي (استخدم: `python -c "import secrets; print(secrets.token_hex(32))"`) |
| `ADMIN_USERNAME` | `alaa_gtech` |
| `ADMIN_PASSWORD` | كلمة مرور قوية |
| `DEBUG` | `false` |
| `KILL_SWITCH_ACTIVE` | `false` |

---

## الخطوة 5: تهيئة قاعدة البيانات

في Render → Web Service → **Shell**:
```bash
python scripts/init_db.py
```
سيطبع لك أول كود تفعيل جاهز.

---

## الخطوة 6: تحديث Flutter

في `lib/services/api_service.dart`:
```dart
const String kBaseUrl = 'https://gtech-api.onrender.com/api/v1';
// ↑ استبدل بـ URL الخاص بك من Render
```

---

## ⚠️ ملاحظة الخطة المجانية على Render

الخطة المجانية تُوقف السيرفر بعد 15 دقيقة من عدم الاستخدام.
أول طلب بعد التوقف يستغرق ~30 ثانية.

**للحل:** استخدم خدمة Uptime Robot (مجانية) لـ ping السيرفر كل 10 دقائق:
- https://uptimerobot.com
- أضف Monitor من نوع HTTP
- الرابط: `https://gtech-api.onrender.com/health`
- كل 10 دقائق

---

## API Endpoints الجاهزة

| Method | Endpoint | الوظيفة |
|--------|----------|---------|
| POST | `/api/v1/licenses/verify` | تفعيل الكود من التطبيق |
| GET  | `/api/v1/licenses/status` | فحص الحالة |
| POST | `/api/v1/licenses/generate` | توليد أكواد (أدمن) |
| POST | `/api/v1/licenses/kill` | تدمير ترخيص (أدمن) |
| GET  | `/api/v1/devices` | قائمة الأجهزة |
| PUT  | `/api/v1/devices/{id}/status` | تغيير حالة جهاز |
| POST | `/api/v1/stealth/enable` | تجميد خفي |
| POST | `/api/v1/stealth/disable` | إلغاء تجميد |
| POST | `/api/v1/devices/{id}/block` | حظر جهاز |
| DELETE | `/api/v1/devices/{id}/block` | رفع حظر |
| GET  | `/api/v1/schedules` | الجداول الزمنية |
| POST | `/api/v1/schedules` | حفظ جدول |
| DELETE | `/api/v1/schedules/{id}` | حذف جدول |
| POST | `/api/v1/admin/login` | دخول لوحة المطور |
| GET  | `/api/v1/admin/overview` | إحصائيات المطور |
| GET  | `/api/v1/admin/licenses` | كل التراخيص |
| GET  | `/api/v1/admin/customers` | كل العملاء |
| GET  | `/health` | فحص السيرفر |
