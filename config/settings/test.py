"""Automated test settings."""

import os

from config.settings.base import *  # noqa: F403

SECRET_KEY = "test-key-not-used-outside-tests-with-enough-length"  # noqa: S105  # pragma: allowlist secret
ALLOWED_HOSTS = ["testserver"]
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "cinematch-tests",
    }
}

if os.getenv("TEST_DATABASE") != "postgresql":
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    }
