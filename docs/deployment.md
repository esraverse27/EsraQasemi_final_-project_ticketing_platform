# راهنمای استقرار (Deployment Runbook)

این سند نحوه اجرای پروژه را با **Docker Compose** (برای دمو/کلاس) و روی **سرور production** توضیح می‌دهد.

---

## ۱. اجرای سریع با Docker Compose (دمو و توسعه)

پیش‌نیاز: Docker Desktop (یا Docker Engine + Compose v2).

1. فایل `.env` را از `.env.example` بسازید و مقادیر زیر را پر کنید:
   ```dotenv
   DJANGO_SETTINGS_MODULE=config.settings.dev
   SECRET_KEY=<حداقل ۵۰ کاراکتر تصادفی>
   PAYMENT_WEBHOOK_SECRET=<حداقل ۳۲ کاراکتر تصادفی>
   POSTGRES_DB=eventplanet_sql
   POSTGRES_USER=ticketing_app
   POSTGRES_PASSWORD=<رمز قوی و منحصربه‌فرد>
   ```
   > `docker-compose.yml` با استفاده از سه متغیر `POSTGRES_*`، مقدار `DATABASE_URL` را برای سرویس‌های داخل کانتینر می‌سازد و `DB_SSLMODE=disable` را روی شبکه داخلی Docker قرار می‌دهد. رمزها در هیچ فایل منبعی ذخیره نمی‌شوند و `.env` در `.gitignore` است.

2. اجرا:
   ```powershell
   docker compose up --build
   ```
   سرویس‌ها:
   | سرویس | نقش |
   |---|---|
   | `db` | PostgreSQL 18 با healthcheck |
   | `redis` | broker/backend برای Celery |
   | `web` | Gunicorn + اجرای خودکار `migrate`، `seed_roles`، `collectstatic` |
   | `celery` | worker برای انقضای رزروها، تطبیق پرداخت‌ها و ارسال اعلان‌ها |
   | `celery-beat` | زمان‌بندی دوره‌ای (هر ۶۰s انقضای رزرو، هر ۳۰۰s تطبیق پرداخت) |

3. آدرس‌ها: `http://localhost:8000/api/docs/` (Swagger)، `/api/redoc/`، `/admin/`.

4. ساخت ادمین و نقش‌ها:
   ```powershell
   docker compose exec web python manage.py createsuperuser
   docker compose exec web python manage.py seed_roles
   ```

> برای استقرار real با کانتینرها، `DJANGO_SETTINGS_MODULE=config.settings.prod` و `TRUST_X_FORWARDED_PROTO=True` را تنها در صورتی فعال کنید که Nginx/پروکسی معتبر هدر `X-Forwarded-Proto` را بازنویسی می‌کند.

---

## ۲. چک‌لیست استقرار Production (بدون Docker یا پشت Nginx)

### الف) متغیرهای محیطی الزامی
| متغیر | توضیح |
|---|---|
| `DJANGO_SETTINGS_MODULE=config.settings.prod` | تنظیمات امن production |
| `SECRET_KEY` | حداقل ۵۰ کاراکتر تصادفی (در کد نیست) |
| `ALLOWED_HOSTS` | دامنه‌های مجاز، مثلاً `api.example.com` |
| `DATABASE_URL` | `postgres://ticketing_app:<secret>@db:5432/eventplanet_sql` |
| `DB_SSLMODE=require` | اتصال TLS به PostgreSQL (پیش‌فرض prod) |
| `PAYMENT_WEBHOOK_SECRET` | حداقل ۳۲ کاراکتر، مستقل از رمز دیتابیس |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | Redis اختصاصی |
| `CSRF_TRUSTED_ORIGINS` | نشانی‌های HTTPS مجاز |
| `TRUST_X_FORWARDED_PROTO=True` | **فقط** پشت پروکسی که هدر را بازنویسی می‌کند |
| `EMAIL_BACKEND` / `DEFAULT_FROM_EMAIL` | سرویس ایمیل واقعی (SMTP) |

> `config.settings.prod` در صورت کوتاه بودن `SECRET_KEY` یا `PAYMENT_WEBHOOK_SECRET`، نبود `ALLOWED_HOSTS` یا `DATABASE_URL`، بلافاصله خطا می‌دهد (fail-closed).

### ب) دیتابیس
- از نقش غیر-superuser `ticketing_app` با مالکیت دیتابیس استفاده کنید (`docs/postgresql-setup.md`).
- `CREATEDB` را در محیط production حذف کنید: `ALTER ROLE ticketing_app NOCREATEDB;`.
- دسترسی شبکه‌ای PostgreSQL را فقط به هاست اپلیکیشن محدود کنید و TLS را الزامی نمایید.
- قبل از هر مهاجرت، از دیتابیس بگیرید: `pg_dump -Fc ... > backup_$(date +%F).dump`.

### ج) راه‌اندازی اپلیکیشن
```powershell
python manage.py check --deploy
python manage.py migrate --noinput
python manage.py seed_roles
python manage.py collectstatic --noinput
python manage.py createsuperuser
```
اجرای سرویس‌ها (مثال با systemd یا supervisor):
```bash
gunicorn --config gunicorn.conf.py config.wsgi:application
celery -A config worker -l info
celery -A config beat -l info
```
Nginx باید:
- ترافیک HTTPS را پایان دهد (terminate) و TLS را الزامی نماید؛
- `X-Forwarded-Proto: https` را **بازنویسی** (نه صرفاً passthrough) کند؛
- `/static/` را از `staticfiles/` سرو کند؛
- `/media/` را با کنترل دسترسی مناسب ارائه دهد.

### د) پایش و نگهداری
- لاگ‌ها را به stdout/Gunicorn هدایت کنید (`gunicorn.conf.py`) و تجمیع لاگ در سرویس خارجی انجام دهید.
- `AuditLog` append-only است؛ آن را برای رویدادهای حساس (پرداخت، refund، صدور/چک‌این بلیت) نگه دارید و از حذف آن جلوگیری کنید.
- Celery Beat: `ticketing.expire_due_reservations` هر ۶۰ ثانیه و `payments.reconcile_stale_payments` هر ۳۰۰ ثانیه اجرا می‌شوند؛ مطمئن شوید **فقط یک**beat فعال است تا کارها تکراری نشوند.
- پشتیبان‌گیری منظم دیتابیس + تست بازیابی؛ چرخش جداگانه رمز دیتابیس و `PAYMENT_WEBHOOK_SECRET`.

### ه) بررسی نهایی امنیتی
```powershell
.\.venv\Scripts\python.exe manage.py check --deploy
.\.venv\Scripts\python.exe manage.py spectacular --file schema.yaml --validate
.\.venv\Scripts\python.exe -m pytest -q
```
هیچ رمز، کلید خصوصی، شماره کارت یا CVV در مخزن کد وجود ندارد؛ ارائه‌دهنده پرداخت فعلی `MOCK` است و برای اتصال به درگاه واقعی فقط کافی است یک کلاس در `apps/payments/providers/` اضافه شود (بدون تغییر در سرویس‌ها).
