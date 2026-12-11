"""
Development settings — your laptop, Docker dev container.
"""
from .base import *  # noqa: F401,F403

DEBUG = True

# In dev, use SQLite if DATABASE_URL is not set
# (Docker sets DATABASE_URL to PostgreSQL)

# Console email in dev unless EMAIL_BACKEND is overridden in .env
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")  # noqa: F405

# In dev/tests, serve static files directly without requiring collectstatic manifest
STORAGES = {
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Show detailed errors
TEMPLATES[0]["OPTIONS"]["debug"] = True  # noqa: F405
