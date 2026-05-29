"""Django settings for the estate_scraper project.

Kept intentionally small: this project is a backend pipeline, not a web app.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "insecure-dev-key-change-me")
DEBUG = _env_bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS", default="*") or ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django_celery_beat",
    "scraper",
]

MIDDLEWARE: list[str] = []

ROOT_URLCONF = "estate_scraper.urls"
WSGI_APPLICATION = "estate_scraper.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        # Path overridable via env var so the file can live on a Docker
        # volume (e.g. SQLITE_PATH=/app/data/db.sqlite3 in compose).
        "NAME": os.getenv("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("DJANGO_TIME_ZONE", "Asia/Baku")
USE_I18N = False
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Project-specific ---
BINA_URL = os.getenv(
    "BINA_URL",
    "https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false",
)
WINDOW_HOURS = int(os.getenv("WINDOW_HOURS", "3"))
OUTPUT_DIR = BASE_DIR / os.getenv("OUTPUT_DIR", "output")
PAGE_TIMEOUT_MS = int(os.getenv("PAGE_TIMEOUT_MS", "45000"))
SEND_ON_EMPTY = _env_bool("SEND_ON_EMPTY", default=False)
# When the Celery worker boots, immediately fire one scrape (instead of
# waiting up to 3h for the next beat tick).
RUN_ON_STARTUP = _env_bool("RUN_ON_STARTUP", default=True)

GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", "Bina.az Scraper")
EMAIL_RECIPIENTS = _env_list("EMAIL_RECIPIENTS")

# --- Celery ---
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60
