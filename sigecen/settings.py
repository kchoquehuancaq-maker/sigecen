"""Configuración de SIGECEN – Sistema Integrado de Gestión y Validación de Cartografía Censal."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nombre, defecto=None):
    return os.environ.get(nombre, defecto)


SECRET_KEY = env("SECRET_KEY", "cambiar-esta-clave-en-produccion")
DEBUG = env("DEBUG", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "*").split(",")]
CSRF_TRUSTED_ORIGINS = [o for o in env("CSRF_TRUSTED_ORIGINS", "http://localhost:8000").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.humanize",
    "seguridad",
    "administrativo",
    "sig",
    "reportes",
    "portal",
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

ROOT_URLCONF = "sigecen.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "seguridad.context_processors.rol",
    ]},
}]
WSGI_APPLICATION = "sigecen.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env("POSTGRES_DB", "sigecen"),
        "USER": env("POSTGRES_USER", "sigecen"),
        "PASSWORD": env("POSTGRES_PASSWORD", "sigecen"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {},
    }
}

# En internet (Render + Supabase) la conexión se indica con una sola variable:
# DATABASE_URL=postgresql://usuario:clave@servidor:5432/base   (se exige SSL)
if env("DATABASE_URL"):
    from urllib.parse import unquote, urlparse
    _u = urlparse(env("DATABASE_URL"))
    DATABASES["default"].update({
        "NAME": _u.path.lstrip("/") or "postgres", "USER": unquote(_u.username or ""),
        "PASSWORD": unquote(_u.password or ""), "HOST": _u.hostname, "PORT": str(_u.port or 5432),
    })
    DATABASES["default"]["OPTIONS"]["sslmode"] = env("POSTGRES_SSLMODE", "require")
elif env("POSTGRES_SSLMODE"):
    DATABASES["default"]["OPTIONS"]["sslmode"] = env("POSTGRES_SSLMODE")

# Detrás del proxy HTTPS de Render
if env("RENDER") or env("HTTPS_PROXY_SSL") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "es"
TIME_ZONE = "America/La_Paz"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", BASE_DIR / "media"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 50 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"

# Seguridad de acceso (RF-01): bloqueo tras intentos fallidos
MAX_INTENTOS_LOGIN = 5
MINUTOS_BLOQUEO = 15

if env("GDAL_LIBRARY_PATH"):
    GDAL_LIBRARY_PATH = env("GDAL_LIBRARY_PATH")
if env("GEOS_LIBRARY_PATH"):
    GEOS_LIBRARY_PATH = env("GEOS_LIBRARY_PATH")

LOGGING = {
    "version": 1,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "loggers": {"sigecen": {"handlers": ["consola"], "level": "INFO"}},
}
