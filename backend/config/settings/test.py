import os

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret-key-for-automated-testing-only"

if os.getenv("TEST_USE_POSTGRES", "0") != "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
            "OPTIONS": {
                "timeout": 20,
            },
        }
    }

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "auth": "1000/minute",
}
