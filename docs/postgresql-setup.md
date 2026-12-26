# PostgreSQL setup and hardening

Local development currently falls back to SQLite unless `DATABASE_URL` is set.
Production must use PostgreSQL.

## 1. Create a dedicated role and database

Run this as a PostgreSQL superuser and replace the placeholder password. The app
role is deliberately **not** a superuser and cannot create roles or databases.

```sql
CREATE ROLE ticketing_app LOGIN PASSWORD 'change-me';
ALTER DATABASE eventplanet_sql OWNER TO ticketing_app;
GRANT ALL PRIVILEGES ON DATABASE eventplanet_sql TO ticketing_app;
```

The role owns its tables after `manage.py migrate`, so no broad `PUBLIC` grants
are needed. Do not use the `postgres` superuser in `DATABASE_URL`.

## 2. Configure the application

Credentials belong **only** in the gitignored `.env` file. `config/settings/base.py`
reads `DATABASE_URL` from the environment (SQLite fallback when unset) and
`config/settings/prod.py` requires it. Never hardcode database passwords in
settings or commit them to source control.

Add to `.env`:

```dotenv
DATABASE_URL=postgres://ticketing_app:change-me@localhost:5432/eventplanet_sql
DB_SSLMODE=prefer
```

For production, use TLS and a strong, unrelated webhook secret:

```dotenv
DATABASE_URL=postgres://ticketing_app:<strong-secret>@db:5432/eventplanet_sql
DB_SSLMODE=require
PAYMENT_WEBHOOK_SECRET=<at-least-32-random-characters>
SECRET_KEY=<at-least-50-random-characters>
```

`config.settings.prod` rejects short `SECRET_KEY`/`PAYMENT_WEBHOOK_SECRET`
values and defaults `DB_SSLMODE` to `require`.

## 3. Test database permissions

Django creates a separate test database when running `pytest`. The role used by
`config.settings.test` therefore needs `CREATEDB` locally, or you should use a
separate test role:

```sql
ALTER ROLE ticketing_app CREATEDB;
```

Remove `CREATEDB` again for production-only roles:

```sql
ALTER ROLE ticketing_app NOCREATEDB;
```

Run the full suite (including row-locking concurrency tests) with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The skip count should be zero when `DATABASE_URL` points at PostgreSQL.

## 4. Operational hardening

- Keep `.env` out of version control (already covered by `.gitignore`).
- Rotate database and webhook secrets independently.
- Restrict PostgreSQL network access to the application host.
- Use a read-only replica for reporting queries if needed; the app role only
  needs write access on the primary.
- Back up the database before schema migrations.
