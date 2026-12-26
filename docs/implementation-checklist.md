# Implementation Checklist

Derived from [`plan.md`](../plan.md). Keep this file updated as phases complete.

## Phase 1 — Project Foundation ✅

- [x] Django project initialized with `manage.py` and `config/`.
- [x] Modular settings (`base.py`, `dev.py`, `test.py`, `prod.py`).
- [x] PostgreSQL support via `DATABASE_URL` (required in production).
  - Development falls back to SQLite until credentials are configured.
- [x] Environment variables via `django-environ` (`.env`, `.env.example`).
- [x] Custom UUID `User` model with email login and case-insensitive uniqueness.
- [x] `UserProfile` with automatic creation and profile updates.
- [x] DRF configured with JWT auth, pagination, filtering, throttling scopes.
- [x] SimpleJWT access/refresh tokens, rotation, blacklist, logout.
- [x] drf-spectacular schema, Swagger UI, and ReDoc.
- [x] Common abstract UUID/timestamp models and default pagination.
- [x] Celery app and Redis/broker configuration (tasks added in later phases).
- [x] Logging, media/static paths, email backend configuration.
- [x] Initial migrations created and applied.

## Phase 2 — Accounts and Permissions ✅

- [x] Business roles as Django groups (`SUPER_ADMIN`, `ADMIN`, `ORGANIZER`,
      `EVENT_MANAGER`, `BOX_OFFICE`, `CUSTOMER`).
- [x] Idempotent `seed_roles` management command with model permissions.
- [x] Registration endpoint assigns `CUSTOMER`, normalizes email, validates
      password strength and duplicate email/phone.
- [x] Auth endpoints: register, login, token refresh, logout.
- [x] Current-user endpoints: `GET/PATCH /api/v1/users/me/`.
- [x] Organization model with statuses and unique slug generation.
- [x] Organization membership with org-scoped roles and uniqueness constraint.
- [x] Organization create/list/detail/member endpoints.
- [x] Custom permission helpers and DRF permission classes.
- [x] Queryset scoping to prevent cross-organization access (IDOR).
- [x] Role-escalation rules for adding members (owner vs manager).
- [x] Platform-admin visibility (staff/superuser/admin role).
- [x] Admin integration for custom user, profile, organizations, memberships.
- [x] Authorization and admin smoke tests (27 passing tests).
- [x] API documentation routes and validated schema generation.

## Phase 3 — Venues and Events ✅

- [x] Venue model with statuses and owner organization.
- [x] Hall model; venue → halls.
- [x] Seating plan versions and seats with uniqueness constraints.
- [x] Event category model.
- [x] Event model with DRAFT default, visibility, and ownership.
- [x] Event session model with timezone/datetime and hall-overlap validation.
- [x] Event approval/submission/publication services.
- [x] Status transition services and audit records.
- [x] Venue/hall/event/session API endpoints with permissions.
- [x] Tests for ownership, schedule validation, and invalid transitions.

## Phase 4 — Ticket Inventory ✅

- [x] Ticket types with Decimal prices and per-order limits.
- [x] Ticket-type-to-seat assignment for assigned seating.
- [x] Database-level session/seat allocation model and constraints.
- [x] Reservations and reservation items with price snapshots.
- [x] Availability selectors and calculations.
- [x] Concurrency-safe reservation service using `transaction.atomic` and
      `select_for_update` (where supported by DB).
- [x] Celery task for reservation expiry and inventory release.
- [x] Reservation endpoints and throttling.
- [x] Oversell/concurrency tests against PostgreSQL (test added; skipped on SQLite).

## Phase 5 — Orders and Payments ✅

- [x] Order and order item models with historical prices.
- [x] Backend total/fee calculation (never trust frontend prices).
- [x] Payment provider abstraction and transaction model.
- [x] Verified, idempotent payment callbacks.
- [x] Order payment endpoint, payment webhook, and refund requests.
- [x] Refund workflow and partial/full refund support.
- [x] Reconciliation strategy for failed/timed-out confirmations.
- [x] Tests for price calculation, duplicate callbacks, and refunds.

## Phase 6 — Digital Tickets ✅

- [x] Ticket issuance after confirmed payment only (idempotent on webhook replay).
- [x] Secure, unique QR tokens (`secrets.token_urlsafe(32)`, 256 bits, no PII).
- [x] Ticket validation (read-only) and atomic single-use check-in.
- [x] Duplicate check-in prevention and refunded/cancelled rejection.
- [x] QR validation/check-in permissions for box office/gate staff (`CanValidateTickets`, 60/min throttle).
- [x] `Notification` model and Celery `send_notification` delivery for payments,
      ticket issuance, refunds, event/session changes (in-app and email).
- [x] Tests for invalid tokens, duplicate check-in, concurrency, and authorization.

## Phase 7 — Finalization ✅

- [x] Complete automated test suite: **102 passing tests on PostgreSQL, 0 skipped**
      (including multi-threaded row-lock concurrency tests).
- [x] Audit log model and append-only application logging (`AuditLog`, no delete/update).
- [x] Permission and security review (IDOR, throttling, HMAC webhooks, secrets, `check --deploy`).
- [x] Query optimization (`select_related`/`prefetch_related` selectors) and index review.
- [x] Docker configuration (`Dockerfile`, `docker-compose.yml`, `entrypoint.sh`,
      `gunicorn.conf.py`, `.dockerignore`).
- [x] Production deployment runbook (`docs/deployment.md`, `.env.example`).
- [x] Final API documentation review: OpenAPI 3 validated with 0 warnings/errors;
      client-facing text localized to Persian (`LANGUAGE_CODE = "fa"`) while
      JSON keys, field names, and enum values stay English.
- [x] Simple Persian RTL web UI (`templates/ui/`, `static/ui/`, `/`) backed by the
      same v1 API, plus idempotent demo data (`manage.py seed_demo_data`) covering
      all project modules.

## Decisions / deviations to revisit

- PostgreSQL is configured via `DATABASE_URL` in `.env` using a dedicated
  least-privilege role; SQLite is only a local fallback when unset. All tests,
  including row-locking concurrency tests, run against PostgreSQL.
- Security hardening completed: no credentials in source, explicit platform
  admin roles (no `is_staff` escalation), cross-org venue binding checks,
  row-locked webhook/refund/order transitions, global + IP-based auth
  throttling, redacted provider/PII fields, and fail-closed production proxy
  trust.
- Organization-specific roles use a `role` choice field on
  `OrganizationMembership` (the plan allowed either that or a `Group` FK).
- Organisation creation is open to any authenticated user and starts as
  `PENDING`; administrative approval endpoints are still pending.
- Event lifecycle includes pragmatic `PENDING_REVIEW`, `APPROVED`, and `REJECTED`
  statuses in addition to the plan's core statuses to support an explicit
  submit/approve/publish workflow.
- A minimal append-only `AuditLog` model/service was added in Phase 3 (ahead of
  Phase 7) to record event/session lifecycle actions.
- Phase 5 uses an in-process `MOCK` payment provider by default. Real gateways
  can be added through `apps/payments/providers/` without changing services.
  Webhooks are authenticated with HMAC-SHA256 over the raw body; production
  requires `PAYMENT_WEBHOOK_SECRET`.
- `Ticket`/`AuditLog`/`Notification` permissions in `seed_roles` apply once
  those models exist; re-run `python manage.py seed_roles` after migrations.
