"""Fast settings for the automated test suite.

Concurrency tests for reservations/payments must eventually run against
PostgreSQL; this module still uses the development SQLite fallback unless
``DATABASE_URL`` is set.
"""
from .dev import *  # noqa: F403,F401

DEBUG = False

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Keep throttles out of the way of functional tests; throttle-specific tests
# should override these settings explicitly.
REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        "anon": None,
        "user": None,
        "register": None,
        "login": None,
        "token_refresh": None,
        "reservation": None,
        "ticket_validation": None,
        "payment_webhook": None,
    },
}
