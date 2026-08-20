from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    REQUIRE_MANUAL_REVIEW=(bool, True),
    WHISPER_VAD_FILTER=(bool, True),
    WHISPER_BEAM_SIZE=(int, 5),
    CELERY_CONCURRENCY=(int, 1),
    MAX_AUTOMATIC_RETRIES=(int, 3),
    RETRY_STALE_MINUTES=(int, 120),
    BUFFER_ENABLED=(bool, False),
)
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="unsafe-development-key")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = [host.strip() for host in env("DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1").split(",") if host.strip()]
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in env("DJANGO_CSRF_TRUSTED_ORIGINS", default="").split(",") if origin.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "podteks",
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
]

ROOT_URLCONF = "config.urls"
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
                "podteks.context_processors.site_context",
            ],
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default="sqlite:///" + str(BASE_DIR / "db.sqlite3")),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "id"
TIME_ZONE = env("PODTEKS_TIME_ZONE", default="Asia/Jakarta")
USE_I18N = True
USE_TZ = True
SITE_ID = 1

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/admin/login/"
LOGIN_REDIRECT_URL = "/admin/"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT", default=not DEBUG, cast=bool)
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False)

PUBLIC_SITE_URL = env("PODTEKS_SITE_URL", default="http://localhost:8000").rstrip("/")
REQUIRE_MANUAL_REVIEW = env("REQUIRE_MANUAL_REVIEW")

CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = 60 * 60 * 6
CELERY_TASK_SOFT_TIME_LIMIT = 60 * 60 * 5
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULE = {
    "poll-approved-sources": {
        "task": "podteks.tasks.poll_sources",
        "schedule": env.int("SOURCE_POLL_INTERVAL_MINUTES", default=15) * 60,
    }
}

WHISPER_MODEL = env("WHISPER_MODEL", default="small")
WHISPER_DEVICE = env("WHISPER_DEVICE", default="cpu")
WHISPER_COMPUTE_TYPE = env("WHISPER_COMPUTE_TYPE", default="int8")
WHISPER_BEAM_SIZE = env.int("WHISPER_BEAM_SIZE", default=5)
WHISPER_VAD_FILTER = env.bool("WHISPER_VAD_FILTER", default=True)
WHISPER_LANGUAGE = env("WHISPER_LANGUAGE", default="") or None
REQUIRED_CONTENT_LANGUAGE = env("REQUIRED_CONTENT_LANGUAGE", default="").strip().lower()
PROCESSING_WINDOW_START_HOUR = env.int("PROCESSING_WINDOW_START_HOUR", default=0)
PROCESSING_WINDOW_END_HOUR = env.int("PROCESSING_WINDOW_END_HOUR", default=24)
MAX_AUDIO_DURATION_SECONDS = env.int("MAX_AUDIO_DURATION_SECONDS", default=14400)
MAX_AUDIO_FILE_BYTES = env.int("MAX_AUDIO_FILE_BYTES", default=536870912)
TEMP_AUDIO_RETENTION_HOURS = env.int("TEMP_AUDIO_RETENTION_HOURS", default=24)
MAX_NEW_EPISODES_PER_POLL = env.int("MAX_NEW_EPISODES_PER_POLL", default=10)
DAILY_PUBLISH_TARGET = env.int("DAILY_PUBLISH_TARGET", default=5)
MAX_AUTOMATIC_RETRIES = env.int("MAX_AUTOMATIC_RETRIES", default=3)
RETRY_STALE_MINUTES = env.int("RETRY_STALE_MINUTES", default=120)
BUFFER_ENABLED = env.bool("BUFFER_ENABLED", default=False)
BUFFER_API_KEY = env("BUFFER_API_KEY", default="")
BUFFER_API_URL = env("BUFFER_API_URL", default="https://api.buffer.com")
BUFFER_ORGANIZATION_ID = env("BUFFER_ORGANIZATION_ID", default="")
BUFFER_CHANNEL_ID = env("BUFFER_CHANNEL_ID", default="")
TELEGRAM_BOT_ENABLED = env.bool("TELEGRAM_BOT_ENABLED", default=False)
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_ALLOWED_USER_IDS = {
    int(user_id)
    for user_id in env("TELEGRAM_ALLOWED_USER_IDS", default="").split(",")
    if user_id.strip().isdigit()
}
TELEGRAM_API_URL = env("TELEGRAM_API_URL", default="https://api.telegram.org").rstrip("/")

SUMMARY_PROVIDER = env("SUMMARY_PROVIDER", default="none")
SUMMARY_ENDPOINT = env("SUMMARY_ENDPOINT", default="")
SUMMARY_MODEL = env("SUMMARY_MODEL", default="")
SUMMARY_API_KEY = env("SUMMARY_API_KEY", default="")
SUMMARY_TIMEOUT_SECONDS = env.int("SUMMARY_TIMEOUT_SECONDS", default=90)
SUMMARY_MAX_INPUT_TOKENS = env.int("SUMMARY_MAX_INPUT_TOKENS", default=12000)
SUMMARY_MAX_OUTPUT_TOKENS = env.int("SUMMARY_MAX_OUTPUT_TOKENS", default=3500)
SUMMARY_PROMPT_VERSION = env("SUMMARY_PROMPT_VERSION", default="podteks-id-v1")

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend" if env("EMAIL_HOST", default="") else "django.core.mail.backends.console.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="admin@podteks.id")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{levelname} {asctime} {name} {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

if not DEBUG and (SECRET_KEY == "unsafe-development-key" or len(SECRET_KEY) < 50):
    raise RuntimeError("DJANGO_SECRET_KEY must be a long random value when DEBUG=false")
