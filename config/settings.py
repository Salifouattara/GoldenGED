import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("GED_ENV", "development") == "development"
SECRET_KEY = os.getenv("GED_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("GED_SECRET_KEY est obligatoire en production.")
    keyfile = BASE_DIR / ".local-secret"
    try:
        with keyfile.open("x") as stream:
            stream.write(get_random_secret_key())
    except FileExistsError:
        pass
    SECRET_KEY = keyfile.read_text()
ALLOWED_HOSTS = os.getenv("GED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
                  "django.contrib.messages", "django.contrib.staticfiles", "ged"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
              "django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND":"django.template.backends.django.DjangoTemplates","APP_DIRS":True,
              "OPTIONS":{"context_processors":["django.template.context_processors.request",
              "django.contrib.auth.context_processors.auth","django.contrib.messages.context_processors.messages"]}}]
DATABASES = {"default":{"ENGINE":"django.db.backends.sqlite3","NAME":BASE_DIR/"db.sqlite3",
                         "OPTIONS":{"timeout":20,"transaction_mode":"IMMEDIATE"}}}
if os.getenv("PGDATABASE"):
    DATABASES["default"] = {"ENGINE":"django.db.backends.postgresql", **{k:os.getenv(v,"") for k,v in
        {"NAME":"PGDATABASE","USER":"PGUSER","PASSWORD":"PGPASSWORD","HOST":"PGHOST","PORT":"PGPORT"}.items()}}
AUTH_USER_MODEL = "ged.Utilisateur"
AUTH_PASSWORD_VALIDATORS = [{"NAME":"django.contrib.auth.password_validation."+v} for v in
    ["UserAttributeSimilarityValidator","MinimumLengthValidator","CommonPasswordValidator","NumericPasswordValidator"]]
LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Abidjan"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR/"staticfiles"
MEDIA_ROOT = Path(os.getenv("GED_STORAGE", BASE_DIR/"private_media"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = not DEBUG
X_FRAME_OPTIONS = "SAMEORIGIN"
