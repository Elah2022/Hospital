"""Django settings for hospital_core project."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-secret-key")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"

# Hosts permitidos: por defecto los locales; en produccion se agregan via env
# DJANGO_ALLOWED_HOSTS="hospital.onrender.com,midominio.com"
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "192.168.20.20", "0.0.0.0"]
_extra_hosts = os.getenv("DJANGO_ALLOWED_HOSTS", "")
if _extra_hosts:
    ALLOWED_HOSTS += [h.strip() for h in _extra_hosts.split(",") if h.strip()]
if DEBUG:
    ALLOWED_HOSTS.append("*")

# Orígenes de confianza para CSRF al servir por HTTPS.
# En produccion: DJANGO_CSRF_TRUSTED_ORIGINS="https://hospital.onrender.com"
CSRF_TRUSTED_ORIGINS = [
    "https://127.0.0.1:8443", "https://localhost:8443", "https://192.168.20.20:8443",
    "http://127.0.0.1:8000", "http://localhost:8000", "http://192.168.20.20:8000",
]
_extra_csrf = os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "")
if _extra_csrf:
    CSRF_TRUSTED_ORIGINS += [o.strip() for o in _extra_csrf.split(",") if o.strip()]


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "corsheaders",
    "rest_framework",
    "django_filters",
    "django_extensions",
    "users",
    "patients",
    "staff.apps.StaffConfig",
    "departments",
    "emergencies",
    "appointments",
    "ui",
    "records",
    "reports",
    "audit.apps.AuditConfig",
    "reception",
    "episodes",
    "billing",
    "rooms",
    "surgery",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # "ui.middleware.AutoLoginMiddleware",  # DESACTIVADO - ya no auto-login
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "ui.middleware.HospitalSettingsMiddleware",
]

# WhiteNoise (estaticos en produccion): se inserta solo si esta instalado,
# para no romper el entorno local hasta que instales requirements.
try:
    import whitenoise  # noqa: F401
    MIDDLEWARE.insert(2, "whitenoise.middleware.WhiteNoiseMiddleware")
except ImportError:
    pass

ROOT_URLCONF = "hospital_core.urls"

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
                "ui.context_processors.hospital_settings",
                "ui.context_processors.dashboard_stats",
            ],
        },
    }
]

WSGI_APPLICATION = "hospital_core.wsgi.application"


DB_ENGINE = os.getenv("DB_ENGINE", "postgresql").lower()

if DB_ENGINE == "sqlite3":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    # Opciones de conexion Postgres. Con el pooler de Neon hay que desactivar
    # las prepared statements (POSTGRES_DISABLE_PREPARED=true) para evitar errores.
    _pg_options = {"sslmode": os.getenv("POSTGRES_SSLMODE", "prefer")}
    if os.getenv("POSTGRES_DISABLE_PREPARED", "false").lower() == "true":
        _pg_options["prepare_threshold"] = None
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "hospital_db"),
            "USER": os.getenv("POSTGRES_USER", "postgres"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "postgres"),
            "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            # Neon/Render exigen SSL -> POSTGRES_SSLMODE=require. Local: "prefer" (no rompe).
            "OPTIONS": _pg_options,
        }
    }

AUTH_USER_MODEL = "users.User"


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Bogota"

USE_I18N = True
USE_L10N = True
USE_TZ = False  # Desactivado para evitar problemas de zona horaria en app de un solo país

# Supported languages
LANGUAGES = [
    ('en', 'English'),
    ('es', 'Español'),
]

# Path for translation files
LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

AUTHENTICATION_BACKENDS = ["users.auth_backends.StaffRequiredBackend"]

# Login/Logout redirects
LOGIN_URL = "/"
LOGIN_REDIRECT_URL = "/admin/"
LOGOUT_REDIRECT_URL = "/"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.BasicAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

STATIC_URL = "static/"
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'hospital_core/static')]
STATIC_ROOT = BASE_DIR / "staticfiles"  # destino de collectstatic (produccion)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ============================================
# ALMACENAMIENTO (archivos subidos + estaticos)
# ============================================
# Por defecto: disco local (igual que hoy). En produccion, USE_S3=true usa
# Cloudflare R2 / S3 para fotos, recetas, audios y adjuntos de chat.
USE_S3 = os.getenv("USE_S3", "false").lower() == "true"

if USE_S3:
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
    AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME")
    AWS_S3_ENDPOINT_URL = os.getenv("AWS_S3_ENDPOINT_URL")  # R2: https://<accid>.r2.cloudflarestorage.com
    AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "auto")
    AWS_S3_CUSTOM_DOMAIN = os.getenv("AWS_S3_CUSTOM_DOMAIN") or None  # dominio publico del bucket
    AWS_QUERYSTRING_AUTH = os.getenv("AWS_QUERYSTRING_AUTH", "false").lower() == "true"
    AWS_DEFAULT_ACL = None
    AWS_S3_FILE_OVERWRITE = False
    _media_storage = {"BACKEND": "storages.backends.s3boto3.S3Boto3Storage"}
    if AWS_S3_CUSTOM_DOMAIN:
        MEDIA_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/"
else:
    _media_storage = {"BACKEND": "django.core.files.storage.FileSystemStorage"}

if not DEBUG:
    try:
        import whitenoise  # noqa: F401
        _static_storage = {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}
    except ImportError:
        _static_storage = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}
else:
    _static_storage = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

STORAGES = {
    "default": _media_storage,
    "staticfiles": _static_storage,
}

# ============================================
# SEGURIDAD EN PRODUCCION (solo cuando DEBUG=False)
# ============================================
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # Render/Neon detras de proxy HTTPS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "false").lower() == "true"
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
    SECURE_CONTENT_TYPE_NOSNIFF = True

# ============================================
# EMAIL CONFIGURATION
# ============================================
# Configure these in your .env file or environment variables
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "false").lower() == "true"
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "noreply@hospital.com")
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "30"))

# For development/testing without real SMTP, use console backend:
# EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# ============================================
# CORS CONFIGURATION (for mobile app)
# ============================================
CORS_ALLOW_ALL_ORIGINS = True  # For development only
CORS_ALLOW_CREDENTIALS = True
