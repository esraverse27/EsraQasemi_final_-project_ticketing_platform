# سامانه بلیت‌فروشی تئاتر و کنسرت

رابط برنامه‌نویسی REST به همراه یک رابط وب ساده (فارسی، RTL) برای پلتفرم فروش بلیت
تئاتر و کنسرت، پیاده‌سازی‌شده بر اساس [`plan.md`](plan.md).

**تکنولوژی‌ها:** Python 3.13، Django 5.2، Django REST Framework، PostgreSQL،
SimpleJWT، drf-spectacular، Celery/Redis، pytest.

**معماری:** *Modular Monolith* — یک اپ جداگانه برای هر حوزه بیزینسی
(`accounts`, `organizations`, `venues`, `events`, `ticketing`, `orders`,
`payments`, `notifications`, `audit`).

> **نکتهٔ فارسی‌سازی:** تمام متونی که به کلاینت نمایش داده می‌شوند (پیام‌های خطا و
> موفقیت، عناوین و متون اعلان، برچسب‌های وضعیت‌ها، عنوان و توضیحات Swagger،
> نام‌های نمایشی مدل‌ها) به **فارسی** هستند و `LANGUAGE_CODE = "fa"` است.
> کلیدهای JSON، نام فیلدها و مقادیر enum (`VALID`, `PAID`, ...) برای حفظ
> قرارداد API و `plan.md` به انگلیسی باقی مانده‌اند.

---

## وضعیت فعلی

**تمام فازهای ۱ تا ۷ تکمیل شده است.**

- کاربر سفارشی با UUID و ورود بر اساس ایمیل + `UserProfile`.
- احراز هویت JWT (ثبت‌نام، لاگین، تازه‌سازی با چرخش و blacklist، خروج).
- گروه‌های نقش با `manage.py seed_roles`: `SUPER_ADMIN`، `ADMIN`، `ORGANIZER`،
  `EVENT_MANAGER`، `BOX_OFFICE`، `CUSTOMER`.
- سازمان‌ها و عضویت‌های سازمانی (`OWNER`، `MANAGER`، `EVENT_EDITOR`، `BOX_OFFICE`).
- مکان، سالن، نقشه صندلی (نسخه‌بندی‌شده) و صندلی با کنترل دسترسی سازمانی.
- دسته رویداد، رویداد و جلسه با چرخه وضعیت، حسابداری تداخل سالن و `AuditLog`.
- نوع بلیت، موجودی، رزرو موقت ۱۵ دقیقه‌ای، تخصیص صندلی و انقضای خودکار با Celery.
- سفارش با اسنپ‌شات تاریخی قیمت و محاسبه سرورِ کارمزد؛ پرداخت با ارائه‌دهنده
  انتزاعی و وب‌هوک امضاشده HMAC-SHA256 و idempotent.
- درخواست و تأیید بازگشت وجه (جزئی/کامل) + آزادسازی موجودی و لغو بلیت‌ها.
- **بلیت دیجیتال:** صدور تنها پس از پرداخت تأییدشده، کد QR تصادفی ۲۵۶ بیتی بدون
  اطلاعات شخصی، اعتبارسنجی و چک‌این اتمیک تک‌باره توسط کارکنان مجاز گیت.
- **اعلان‌ها:** مدل `Notification` + وظیفه Celery برای پرداخت، صدور بلیت،
  بازگشت وجه، لغو/تعویق رویداد و تغییر زمان‌بندی جلسه.
- **استقرار:** `Dockerfile`، `docker-compose.yml`، `gunicorn.conf.py` و
  [راهنمای استقرار](docs/deployment.md).
- **رابط وب ساده** (`/`) فارسی و RTL روی همان API نسخه ۱: ورود/ثبت‌نام، رویدادها،
  جلسات و موجودی، رزرو، سفارش و پرداخت دمو، بلیت و QR، چک‌این گیت، اعلان‌ها و نمای کلی.
- **داده‌های دمو:** `manage.py seed_demo_data` (تکرارپذیر، از طریق سرویس‌های بیزینسی
  و وب‌هوک امضاشده) تمام بخش‌های پروژه را پر می‌کند.
- مستندات OpenAPI 3 (Swagger UI / ReDoc) با عنوان و توضیحات فارسی.
- **۱۰۲ تست گذرنده روی PostgreSQL** (شامل تست‌های Concurrency با قفل ردیف، ۰ اسکیپ)؛
  SQLite فقط fallback محلی هنگام نبود `DATABASE_URL` است.

---

## ساختار پروژه

```text
config/
    settings/
        base.py        # تنظیمات مشترک (زبان فارسی، DRF، JWT، Celery، Logging)
        dev.py         # توسعه محلی (fallback به SQLite)
        test.py        # تست‌ها (ایمیل locmem، Celery eager، بدون throttle)
        prod.py        # production (PostgreSQL و TLS الزامی)
    celery.py
    urls.py
    wsgi.py / asgi.py  # پیش‌فرض: config.settings.prod

apps/
    common/            # مدل‌های انتزاعی UUID/زمان، pagination، رابط وب، seed_demo_data
    accounts/          # کاربر، پروفایل، نقش‌ها، احراز هویت
    organizations/     # سازمان و عضویت
    venues/            # مکان، سالن، نقشه صندلی، صندلی
    events/            # رویداد، جلسه و چرخه وضعیت
    ticketing/         # نوع بلیت، رزرو، تخصیص صندلی، بلیت و QR/Check-in
    orders/            # سفارش و آیتم‌ها، محاسبه قیمت سرور
    payments/          # پرداخت، refund، وب‌هوک، ارائه‌دهنده، تطبیق
    notifications/     # اعلان و وظیفه Celery
    audit/             # AuditLog فقط-افزودنی

templates/ui/          # رابط وب ساده (فارسی، RTL)
static/ui/             # style.css و app.js (بدون وابستگی خارجی)
Dockerfile  docker-compose.yml  entrypoint.sh  gunicorn.conf.py  .dockerignore
docs/
    implementation-checklist.md
    postgresql-setup.md
    deployment.md
```

منطق بیزینس در `services/`، کوئری‌های پیچیده خواندنی در `selectors/`،
اعتبارسنجی/نمایش در `serializers.py` و viewها نازک‌اند.

---

## راه‌اندازی سریع (Windows PowerShell)

```powershell
# ۱. محیط مجازی و وابستگی‌ها
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# ۲. فایل محیطی (رمزها فقط در .env، که gitignored است)
Copy-Item .env.example .env
# SECRET_KEY، PAYMENT_WEBHOOK_SECRET و در صورت تمایل DATABASE_URL را تنظیم کنید

# ۳. دیتابیس، نقش‌ها و داده‌های دمو
python manage.py migrate
python manage.py seed_demo_data   # شامل seed_roles + داده‌های نمونه تمام بخش‌ها

# ۴. اجرا
python manage.py runserver
```

- **رابط وب ساده:** <http://127.0.0.1:8000/>
- API: `/api/v1/`
- Swagger: <http://127.0.0.1:8000/api/docs/>
- ReDoc: <http://127.0.0.1:8000/api/redoc/>
- Django Admin: <http://127.0.0.1:8000/admin/>

برای اجرا با **Docker Compose** و استقرار **Production** به
[`docs/deployment.md`](docs/deployment.md) مراجعه کنید.

---

## رابط وب ساده و داده‌های دمو

`python manage.py seed_demo_data` یک بار اجرا یا چند بار تکرار می‌شود (idempotent)
و بدون دور زدن هیچ‌یک از قوانین بیزینسی، داده‌های زیر را می‌سازد:
کاربران `admin` / `owner` / `boxoffice` / `customer` / `other` با گذرواژه
`DemoPass!123` و نقش‌ها و عضویت‌های سازمانی، دو سازمان (فعال و در انتظار بررسی)،
مکان/سالن/نقشه صندلی/صندلی، دسته‌بندی رویداد، سه رویداد (`PUBLISHED`،
`PENDING_REVIEW`، `DRAFT`)، دو جلسه `ON_SALE`، نوع بلیت عادی و ویژه با تخصیص
صندلی، یک رزرو فعال، یک سفارش پرداخت‌شده با بلیت‌های `VALID` و `USED` (چک‌این
توسط باکس‌آفیس)، یک درخواست بازگشت وجه، اعلان‌ها و گزارش‌های `AuditLog`.

رابط وب (`/`) از همان اندپوینت‌های `/api/v1/` با JWT استفاده می‌کند و جریان کامل
زیر را پوشش می‌دهد:

1. ورود با یکی از حساب‌های دمو (دکمه‌های آماده در صفحه) یا ثبت‌نام.
2. مشاهده رویدادها، جلسات، موجودی هر نوع بلیت و ایجاد رزرو ۱۵ دقیقه‌ای.
3. ایجاد سفارش و پرداخت، سپس «تأیید پرداخت دمو» که فقط در `DEBUG=True` و
   ارائه‌دهنده `MOCK` فعال است و **همچنان از سرویس واقعی وب‌هوک امضاشده HMAC
   و صدور بلیت پس از پرداخت تأییدشده عبور می‌کند** (رمز وب‌هوک از کلاینت ارسال
   نمی‌شود و وظایف اعلان بدون Redis به‌صورت eager اجرا می‌شوند).
4. مشاهده بلیت‌ها و کپی `qr_token`، سپس ورود با حساب `boxoffice@example.com`
   و اعتبارسنجی / چک‌این تک‌باره از برگه «بلیت‌ها و گیت».
5. مشاهده اعلان‌ها و علامت‌گذاری خوانده‌شده؛ حساب `admin@example.com` علاوه بر
   این‌ها «نمای کلی» سازمان‌ها، مکان‌ها، پرداخت‌ها و بازگشت وجه‌ها را می‌بیند.

> در استقرار production (`DEBUG=False`) اندپوینت `/demo/confirm-payment/` وجود
> ندارد و پرداخت تنها از طریق فراخوان امضاشده ارائه‌دهنده تأیید می‌شود.

---

## PostgreSQL و امنیت دیتابیس

Production حتماً از PostgreSQL استفاده می‌کند؛ بدون `DATABASE_URL` توسعه محلی به
SQLite بازمی‌گردد. از نقش اختصاصی غیر-superuser `ticketing_app` (مالک
`eventplanet_sql`) استفاده کنید و رمز را تنها در `.env` نگه دارید:
جزئیات در [`docs/postgresql-setup.md`](docs/postgresql-setup.md).

```dotenv
DATABASE_URL=postgres://ticketing_app:<strong-secret>@localhost:5432/eventplanet_sql
DB_SSLMODE=prefer
```

`config.settings.prod` موارد زیر را الزامی می‌کند: `SECRET_KEY ≥ 50`،
`PAYMENT_WEBHOOK_SECRET ≥ 32`، `ALLOWED_HOSTS`، `DATABASE_URL`،
`DB_SSLMODE=require`، HTTPS/HSTS، و اعتماد به `X-Forwarded-Proto` تنها با
`TRUST_X_FORWARDED_PROTO=True`.

> تست‌های Concurrency نیازمند PostgreSQL (`select_for_update`) هستند؛ تمام ۱۰۲ تست
> با `DATABASE_URL` تنظیم‌شده روی PostgreSQL اجرا شده و ۰ اسکیپ دارند.

---

## احراز هویت

| متد | اندپوینت | توضیح |
|---|---|---|
| POST | `/api/v1/auth/register/` | ثبت‌نام مشتری |
| POST | `/api/v1/auth/login/` | دریافت access + refresh |
| POST | `/api/v1/auth/token/refresh/` | چرخش refresh token |
| POST | `/api/v1/auth/logout/` | سیاه‌فهرست کردن refresh (نیاز به احراز) |
| GET | `/api/v1/users/me/` | اطلاعات کاربر جاری |
| PATCH | `/api/v1/users/me/` | به‌روزرسانی حساب/پروفایل |

هدر مجوز: `Authorization: Bearer <access>` (عمر access ۱۵ دقیقه، refresh ۷ روز).

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"email":"customer@example.com","password":"Str0ngPass!234","first_name":"Test"}'

curl -X POST http://127.0.0.1:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"customer@example.com","password":"Str0ngPass!234"}'
```

---

## سازمان‌ها

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/organizations/` | سازمان‌های قابل مشاهده کاربر؛ ادمین پلتفرم همه را می‌بیند |
| POST | `/api/v1/organizations/` | هر کاربر احرازشده (سازنده `OWNER` می‌شود) |
| GET | `/api/v1/organizations/{id}/` | اعضای فعال و ادمین پلتفرم |
| PATCH | `/api/v1/organizations/{id}/` | `OWNER`/`MANAGER` و ادمین پلتفرم |
| GET/POST | `/api/v1/organizations/{id}/members/` | اعضا / affiliation عضو جدید |

سازمان جدید با وضعیت `PENDING` ساخته می‌شود. `OWNER` می‌تواند هر نقشی بدهد؛
`MANAGER` فقط `EVENT_EDITOR`/`BOX_OFFICE`. نقش‌های سازمانی هرگز به organization
دیگر سرایت نمی‌کنند.

---

## مکان‌ها (Venues)

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/venues/` | عمومی: مکان‌های فعال؛ اعضا مکان‌های غیرفعال خود را هم می‌بینند |
| POST/PATCH | `/api/v1/venues/`، `/api/v1/venues/{id}/` | ادمین پلتفرم یا `OWNER`/`MANAGER` organization مالک |
| GET/POST | `/api/v1/venues/{venue_id}/halls/` | خواندن بر اساس دید مکان؛ ایجاد برای مدیر مکان |
| GET/PATCH | `/api/v1/halls/{id}/` | به دنبال دید مکان |
| GET/POST | `/api/v1/halls/{hall_id}/seating-plans/` | به دنبال دید مکان |
| GET/POST | `/api/v1/seating-plans/{plan_id}/seats/` | خواندن/ایجاد گروهی صندلی |

نقشه صندلی‌ها به ازای هر سالن نسخه‌بندی می‌شود و `(seating_plan, section, row, seat_number)` یکتاست.

---

## رویدادها و جلسات

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/event-categories/` | عمومی (دسته‌های فعال) |
| GET | `/api/v1/events/` | عمومی: رویدادهای منتشرشده عمومی؛ اعضا/ادمین موارد مربوط به خود را هم می‌بینند |
| POST | `/api/v1/events/` | ادمین پلتفرم یا `OWNER`/`MANAGER`/`EVENT_EDITOR` |
| GET | `/api/v1/events/{slug}/` | جزئیات عمومی؛ خصوصی نیازمند عضویت/ادمین |
| POST | `/api/v1/events/{id}/submit/` | مدیر/ویرایشگر رویداد |
| POST | `/api/v1/events/{id}/approve/`، `reject/`، `complete/` | فقط ادمین پلتفرم |
| POST | `/api/v1/events/{id}/publish/` | ادمین پلتفرم یا `OWNER`/`MANAGER` |
| POST | `/api/v1/events/{id}/cancel/` | مدیر/ویرایشگر/ادمین |
| GET/POST | `/api/v1/events/{event_id}/sessions/` | جلسات قابل مشاهده / ایجاد |
| GET/PATCH | `/api/v1/sessions/{id}/` | خواندن طبق دید رویداد؛ ویرایش برای مجاز |
| POST | `/api/v1/sessions/{id}/on-sale/`، `cancel/`، `postponed/` | مدیر/ویرایشگر/ادمین |
| GET | `/api/v1/sessions/{id}/availability/` | خلاصه عمومی موجودی و وضعیت فروش |

چرخه رویداد: `DRAFT → PENDING_REVIEW → APPROVED → PUBLISHED` (با قوانین رد/لغو/تکمیل).
جلسه فقط وقتی رویداد `PUBLISHED` باشد می‌تواند `ON_SALE` شود؛ تداخل سالن و تعلق نقشه
صندلی به سالن اعتبارسنجی می‌شود و تغییرات مهم در `AuditLog` ثبت می‌گردند.

---

## بلیت‌فروشی و رزرو

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET/POST | `/api/v1/sessions/{session_id}/ticket-types/` | خواندن طبق دید رویداد؛ ایجاد برای مجاز |
| GET/PATCH | `/api/v1/ticket-types/{id}/` | مشابه ردیف بالا |
| POST | `/api/v1/ticket-types/{id}/seats/` | اختصاص صندلی‌های جلسه به نوع بلیت |
| GET | `/api/v1/sessions/{session_id}/ticket-availability/` | موجودی هر نوع بلیت |
| POST | `/api/v1/sessions/{session_id}/reservations/` | کاربر احرازشده (رزرو موقت ۱۵ دقیقه، دارای throttle) |
| GET | `/api/v1/reservations/me/` | رزروهای خود کاربر |
| GET | `/api/v1/reservations/{id}/` | مالک / ادمین |
| POST | `/api/v1/reservations/{id}/cancel/` | مالک / ادمین (فقط رزرو فعال) |

رزروها در تراکنش با قفل ردیف ساخته می‌شوند و `SessionSeatAllocation` از رزرو دوگانه
یک صندلی جلوگیری می‌کند. وظیفه `ticketing.expire_due_reservations` هر ۶۰ ثانیه
رزروهای منقضی را آزاد می‌کند.

---

## سفارش‌ها و پرداخت

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/orders/` | سفارش‌های خود، سازمان خود، یا همه برای ادمین |
| POST | `/api/v1/orders/` | مالک رزرو |
| GET | `/api/v1/orders/{id}/` | فقط‌خواندنی، طبق دید فوق |
| POST | `/api/v1/orders/{id}/payments/` | مالک سفارش / ادمین |
| GET | `/api/v1/payments/`، `/api/v1/payments/{id}/` | طبق دید سفارش |
| POST | `/api/v1/payments/webhooks/{provider}/` | فراخوان ارائه‌دهنده؛ امضای HMAC، بدون session |
| POST | `/api/v1/payments/{id}/refunds/` | مالک سفارش / ادمین |
| GET | `/api/v1/refunds/`، `/api/v1/refunds/{id}/` | طبق دید پرداخت |
| POST | `/api/v1/refunds/{id}/approve/` | فقط ادمین پلتفرم |

نکات:
- جمع سفارش از اسنپ‌شات رزرو محاسبه می‌شود (`SERVICE_FEE_RATE=0.05`)؛ قیمت فعلی
  نوع بلیت و ورودی کلاینت هرگز مورد اعتماد نیست.
- وب‌هوک‌ها با `X-Payment-Signature: <hmac_sha256(raw_body, secret)>` و `event_id`
  اعتبارسنجی و idempotent می‌شوند؛ مبلغ و ارز باید دقیقاً برابر سفارش باشند.
- بازگشت وجه کامل، تخصیص صندلی‌ها را آزاد و بلیت‌های معتبر را `REFUNDED` می‌کند.
- `payments.reconcile_stale_payments` هر ۳۰۰ ثانیه پرداخت‌های بدون تأیید را تطبیق می‌دهد.
- ارائه‌دهنده فعلی `MOCK` است؛ شماره کارت/CVV ذخیره نمی‌شود.

---

## بلیت‌های دیجیتال، QR و چک‌این

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/tickets/` | بلیت‌های خود یا سازمان گیت؛ ادمین همه را می‌بیند |
| GET | `/api/v1/tickets/{id}/` | مشابه ردیف بالا |
| POST | `/api/v1/tickets/validate/` | کارکنان مجاز گیت/باکس‌آفیس (فقط بررسی، بدون مصرف) |
| POST | `/api/v1/tickets/check-in/` | کارکنان مجاز گیت/باکس‌آفیس (مصرف اتمیک یک‌باره) |

هر بلیت تنها پس از وب‌هوک معتبر `SUCCESS` صادر می‌شود و `qr_token` آن با
`secrets.token_urlsafe(32)` (۲۵۶ بیت) ساخته می‌شود و **هیچ اطلاعات شخصی** ندارد.
چک‌این با `select_for_update(of=("self",))` انجام می‌شود؛ بلیت تکراری، لغوشده یا
بازگشت‌وجه‌شده رد می‌شود و `checked_in_by` + `AuditLog` ثبت می‌گردد.
مجوز گیت: ادمین پلتفرم، نقش `BOX_OFFICE`، یا `OWNER`/`MANAGER`/`BOX_OFFICE`
**در همان سازمان برگزارکننده**.

---

## اعلان‌ها

| متد | اندپوینت | دسترسی |
|---|---|---|
| GET | `/api/v1/notifications/` | اعلان‌های خود کاربر |
| GET | `/api/v1/notifications/{id}/` | فقط مالک |
| POST | `/api/v1/notifications/{id}/mark-read/` | فقط مالک |

اعلان‌ها با وظیفه Celery `send_notification` (درون‌برنامه‌ای یا ایمیل) برای
تأیید/شکست پرداخت، صدور بلیت، بازگشت وجه، لغو/تعویق رویداد و تغییر زمان جلسه ارسال می‌شوند.
تمام عناوین و متون به فارسی‌اند.

---

## نقش‌ها و امنیت

| نقش | کاربرد |
|---|---|
| `SUPER_ADMIN` | دسترسی کامل پلتفرم |
| `ADMIN` | بررسی و مدیریت سازمان، رویداد، مکان و نظارت |
| `ORGANIZER` | مالک سازمان، رویداد، جلسه، نوع بلیت |
| `EVENT_MANAGER` | مدیریت رویداد/جلسه/موجودی |
| `BOX_OFFICE` | مشاهده جلسات و اعتبارسنجی/چک‌این بلیت |
| `CUSTOMER` | مرور، رزرو، خرید و مشاهده بلیت‌های خود |

- `is_staff` **هیچ** اختیار بیزینسی پلتفرم نمی‌دهد؛ ادمین پلتفرم نیازمند نقش
  `ADMIN`/`SUPER_ADMIN` یا `is_superuser` است.
- جداسازی tenant در selectorها، قفل ردیف در عملیات مالی/موجودی/چک‌این، پنهان‌سازی
  PII و داده‌های ارائه‌دهنده (`SAFE_PAYLOAD_KEYS`)، `AuditLog` فقط-افزودنی، و
  throttleهای سراسری و IP-محور (لاگین ۱۰/دقیقه، ثبت‌نام ۵/ساعت، رزرو ۳۰/دقیقه،
  اعتبارسنجی بلیت ۶۰/دقیقه، وب‌هوک ۱۲۰/دقیقه).

---

## تست‌ها

```bash
pytest -q
# 102 passed in ... (PostgreSQL, 0 skipped)
```

پوشش تست‌ها: احراز هویت و نقش‌ها، organization و جداسازی بین‌سازمانی، چرخه
مکان/رویداد/جلسه، رزرو و موجودی، محاسبه قیمت و وب‌هوک امضاشده/idempotent،
بازگشت وجه، صدور بلیت، QR بدون PII، مجوز گیت، چک‌این تکراری/لغوشده/بازگشت‌وجه‌شده،
اعلان‌ها، فارسی‌سازی، رابط وب و تأیید پرداخت دمو، و **تست‌های Concurrency
چندرشته‌ای روی PostgreSQL** برای سفارش، پرداخت، بازگشت وجه و چک‌این.

---

## مستندات بیشتر

- [چک‌لیست فازها](docs/implementation-checklist.md)
- [راه‌اندازی و سخت‌سازی PostgreSQL](docs/postgresql-setup.md)
- [استقرار Production و Docker](docs/deployment.md)
- OpenAPI: `/api/schema/`، Swagger: `/api/docs/`، ReDoc: `/api/redoc/`
