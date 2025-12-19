import os
from pathlib import Path
import datetime
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / '.env')
# ---------------------------------------------------
# Core Django Settings
# ---------------------------------------------------
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-dev-key")

DEBUG = False

ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.commons",
    "apps.zoning",
    "apps.notifications",
    "apps.storage",
    "apps.metadata",
    "django_celery_results",
    "django_celery_beat",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------
# Database (Mapped from your env usage)
# ---------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }
}

# ---------------------------------------------------
# Static & Media
# ---------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------
# Logging (your daily log logic)
# ---------------------------------------------------
current_date = datetime.datetime.now().strftime("%Y-%m-%d")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "file": {
            "level": "INFO",
            "class": "logging.FileHandler",
            "filename": BASE_DIR / f"src/logs/logs_{current_date}.log",
        },
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["file", "console"],
        "level": "INFO",
    },
}

# ---------------------------------------------------
# External APIs & URLs (FROM YOUR SCRIPT)
# ---------------------------------------------------
PARCEL_SYNC_URL = "http://18.220.142.206:5007/sync-city"
BASE_TT_SUMMARY_URL = "https://3.145.77.185:8077/summary/load"
PLU_BULK_REQUEST_URL = "http://3.129.223.94:8050/predict"
CONTROL_PREDICT_BASE_URL = "http://3.129.223.94:8020/predict"
PLU_FLAG_PREDICT_URL = "http://3.129.223.94:8040/predict"

# ---------------------------------------------------
# AWS
# ---------------------------------------------------
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS")
AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_BUCKET_CITYMETA")
AWS_REGION = os.getenv("AWS_REGION")

# ---------------------------------------------------
# API KEYS
# ---------------------------------------------------
API_KEY = os.getenv("API_KEY")
API_KEY_APRIL = os.getenv("API_KEY_APRIL")

# ---------------------------------------------------
# PLU & ZONING CONSTANTS
# ---------------------------------------------------
STANDARD_CTRL_COLUMNS = [
    "min_lot_area_sq_ft",
    "min_lot_width_ft",
    "max_building_height_ft",
    "max_far",
    "open_space_percentage",
    "private_open_space_percentage",
    "min_front_yard_ft",
    "min_rear_yard_ft",
    "max_coverage",
    "max_impervious_coverage_percentage",
    "min_side_yard_ft",
    "min_side_yard_at_least_one_ft",
    "min_side_yard_both_ft",
    "min_landscaped_space_percentage",
]

FLAG_TYPES = [
    ["SFD", "single_family_permitted"],
    ["MFD", "multi_family_permitted"],
    ["COM", "commercial_uses_permitted"],
    ["IND", "industrial"],
    ["ADU", "adu_local_permitted"],
    ["STR", "short_term_rentals_permitted"],
    ["TFD", "two_family_permitted"],
]

FLAG_ALL_COLUMNS = [
    "single_family_permitted",
    "multi_family_permitted",
    "commercial_uses_permitted",
    "industrial",
    "adu_local_permitted",
    "two_family_permitted",
    "short_term_rentals_permitted",
]

ZONE_FLAGS = {
    ".INGLE.FAM": "flag_single_family_permitted",
    ".ULTI.FAM": "flag_multi_family_permitted",
    ".WO.FAM": "flag_two_family_permitted",
    "INDUST": "flag_industrial_permitted",
    "COMMER": "flag_commercial_permitted",
}

OPTIONS = ["z", "zpt", "zptct", "zct"]

FILES_ORDERS = {
    "z": ["gid", "city_id", "zone_code", "zone_name", "zone_type", "zone_sub_type", "zone_guide", "zone_code_link"],
    "zct": ["gid", "city_id", "zone_code", "zone_name", "zone_type", "zone_sub_type", "zone_guide", "zone_code_link", "controls_jsonb"],
    "zpt": ["gid", "city_id", "zone_code", "zone_name", "zone_type", "zone_sub_type", "zone_guide", "zone_code_link", "permitted_land_uses"],
    "zptct": ["gid", "city_id", "zone_code", "zone_name", "zone_type", "zone_sub_type", "zone_guide", "zone_code_link", "permitted_land_uses", "controls_jsonb"],
}



CELERY_BROKER_URL = "redis://localhost:6379/0"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_BACKEND = "django-db"

CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 60 * 60 * 6  # 6 hours