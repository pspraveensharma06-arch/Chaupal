"""Raay settings. Everything secret or environment-specific comes from .env."""
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=""):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


DEBUG = env_bool("DEBUG", False)
SECRET_KEY = env("SECRET_KEY") or ("dev-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be set when DEBUG is off")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:8000")
SITE_URL = (env("SITE_URL") or env("RENDER_EXTERNAL_URL") or "http://localhost:8000").rstrip("/")
# Hosts set these automatically: Render (RENDER_EXTERNAL_HOSTNAME), Azure App Service (WEBSITE_HOSTNAME)
for _host in (env("RENDER_EXTERNAL_HOSTNAME"), env("WEBSITE_HOSTNAME")):
    if _host:
        ALLOWED_HOSTS.append(_host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{_host}")
if not env("SITE_URL") and not env("RENDER_EXTERNAL_URL") and env("WEBSITE_HOSTNAME"):
    SITE_URL = f"https://{env('WEBSITE_HOSTNAME')}"
# Serve uploaded photos / voice notes from Django itself (fine for a demo; use Nginx/S3 for real traffic)
SERVE_MEDIA = env_bool("SERVE_MEDIA", DEBUG)
REDIS_URL = env("REDIS_URL")

INSTALLED_APPS = [
    "daphne",  # makes runserver speak WebSockets
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.humanize",
    "channels",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "tailwind",
    "theme",
    "accounts",
    "polls",
    "comments",
    "moderation",
    "chaupal",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "accounts.middleware.OnboardingMiddleware",
]

ROOT_URLCONF = "raay.urls"
WSGI_APPLICATION = "raay.wsgi.application"
ASGI_APPLICATION = "raay.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "polls.context_processors.sidebar",
            ],
        },
    },
]

DATABASES = {
    "default": dj_database_url.parse(env("DATABASE_URL"), conn_max_age=600)
    if env("DATABASE_URL")
    else {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# --- Cache, Channels, Celery: Redis when available, in-process fallback for local dev ---
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [REDIS_URL]}}}
    CELERY_BROKER_URL = REDIS_URL
    VOTE_COUNTER_BACKEND = "redis"
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    CELERY_TASK_ALWAYS_EAGER = True
    VOTE_COUNTER_BACKEND = "db"

CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_TASK_IGNORE_RESULT = True

# --- Auth ---
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
SITE_ID = 1

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_LOGOUT_ON_GET = False
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAdapter"
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {"client_id": GOOGLE_CLIENT_ID, "secret": env("GOOGLE_CLIENT_SECRET"), "key": ""},
        "SCOPE": ["profile", "email"],
    }
}

# One-tap demo account on the login page. On by default only in DEBUG; keep it off in production.
DEMO_LOGIN = env_bool("DEMO_LOGIN", DEBUG)

SMS_PROVIDER = env("SMS_PROVIDER", "console")
MSG91_AUTH_KEY = env("MSG91_AUTH_KEY")
MSG91_TEMPLATE_ID = env("MSG91_TEMPLATE_ID")
TWOFACTOR_API_KEY = env("TWOFACTOR_API_KEY")

VAPID_PUBLIC_KEY = env("VAPID_PUBLIC_KEY")
VAPID_PRIVATE_KEY = env("VAPID_PRIVATE_KEY")
VAPID_CLAIM_EMAIL = env("VAPID_CLAIM_EMAIL", "admin@example.com")

BHASHINI_API_KEY = env("BHASHINI_API_KEY")
BHASHINI_INFERENCE_URL = env("BHASHINI_INFERENCE_URL", "https://dhruva-api.bhashini.gov.in/services/inference/pipeline")
BHASHINI_TRANSLATION_SERVICE_ID = env("BHASHINI_TRANSLATION_SERVICE_ID", "ai4bharat/indictrans-v2-all-gpu--t4")
BHASHINI_TRANSLITERATION_SERVICE_ID = env("BHASHINI_TRANSLITERATION_SERVICE_ID", "ai4bharat/indicxlit--cpu-fsv2")

GRIEVANCE_OFFICER = {
    "name": env("GRIEVANCE_OFFICER_NAME", "Naam yahan likhein"),
    "email": env("GRIEVANCE_OFFICER_EMAIL", "grievance@example.com"),
    "address": env("GRIEVANCE_OFFICER_ADDRESS", "Pata yahan likhein"),
}

# --- Raay rules ---
RAAY_QUESTIONS_PER_DAY = 10
RAAY_VOTE_CHANGE_MINUTES = 5
RAAY_REPORTS_TO_HIDE = 5
RAAY_DAILY_HOUR_IST = 20
RATELIMIT_VIEW = "polls.views.ratelimited"

# --- i18n ---
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False
USE_TZ = True

# --- Static / media ---
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT")) if env("MEDIA_ROOT") else BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
TAILWIND_APP_NAME = "theme"

# --- Security ---
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
