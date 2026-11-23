"""Test settings: run the suite against in-memory SQLite.

The development MySQL user may not be allowed to create `test_*` databases,
so tests use an isolated in-memory database instead.

Usage: python manage.py test --settings=config.settings_test
"""

from .settings import *  # noqa: F401,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# Password hashing dominates the runtime of the test suite, so the fast
# (insecure) hasher is used for tests only.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Automated tests use the in-memory test email backend, so no SMTP server
# and no real Gmail credentials are needed to run the test suite.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
