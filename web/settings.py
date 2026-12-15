import os
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
HOSTED = bool(os.environ.get("VERCEL"))
BUILD_STATIC = os.environ.get("BUILD_STATIC") == "1"
DEBUG = False
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if HOSTED and not BUILD_STATIC:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY is required for hosted deployment")
    path = Path(os.environ.get("APP_DATA_DIR", "/tmp/stripe-static" if BUILD_STATIC else BASE_DIR / "data"))
    path.mkdir(parents=True, exist_ok=True)
    keyfile = path / "secret.key"
    if not keyfile.exists():
        from django.core.management.utils import get_random_secret_key
        try:
            with keyfile.open("x") as stream:
                os.chmod(keyfile, 0o600)
                stream.write(get_random_secret_key())
        except FileExistsError:
            pass
    SECRET_KEY = keyfile.read_text()
ALLOWED_HOSTS = [s.strip() for s in os.environ.get("DJANGO_ALLOWED_HOSTS","localhost,127.0.0.1,[::1]").split(",") if s.strip()]
for name in ("VERCEL_URL","VERCEL_PROJECT_PRODUCTION_URL","VERCEL_BRANCH_URL"):
    if os.environ.get(name):
        ALLOWED_HOSTS.append(os.environ[name])
CSRF_TRUSTED_ORIGINS = ["https://" + h for h in ALLOWED_HOSTS if not h.startswith((".", "*"))] if HOSTED else []
INSTALLED_APPS = ["django.contrib.admin","django.contrib.auth","django.contrib.contenttypes","django.contrib.sessions","django.contrib.messages","django.contrib.staticfiles","web"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware","whitenoise.middleware.WhiteNoiseMiddleware","django.contrib.sessions.middleware.SessionMiddleware","django.middleware.common.CommonMiddleware","django.middleware.csrf.CsrfViewMiddleware","django.contrib.auth.middleware.AuthenticationMiddleware","django.contrib.messages.middleware.MessageMiddleware","django.middleware.clickjacking.XFrameOptionsMiddleware","web.views.PrivateResponses"]
ROOT_URLCONF = "web.urls"
WSGI_APPLICATION = "web.wsgi.application"
TEMPLATES = [{"BACKEND":"django.template.backends.django.DjangoTemplates","DIRS":[BASE_DIR/"web"/"templates"],"APP_DIRS":True,"OPTIONS":{"context_processors":["django.template.context_processors.request","django.contrib.auth.context_processors.auth","django.contrib.messages.context_processors.messages"]}}]
if HOSTED and not BUILD_STATIC and not os.environ.get("DATABASE_URL"):
    raise ImproperlyConfigured("Persistent PostgreSQL DATABASE_URL is required on Vercel")
DATA = Path(os.environ.get("APP_DATA_DIR", BASE_DIR/"data"))
if not HOSTED:
    DATA.mkdir(parents=True, exist_ok=True)
DATABASES = {"default": dj_database_url.config(default="sqlite:///"+str(DATA/"app.sqlite3"),conn_max_age=0)}
if HOSTED and not BUILD_STATIC and DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Vercel requires PostgreSQL")
AUTH_PASSWORD_VALIDATORS = [{"NAME":"django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},{"NAME":"django.contrib.auth.password_validation.MinimumLengthValidator","OPTIONS":{"min_length":12}},{"NAME":"django.contrib.auth.password_validation.CommonPasswordValidator"},{"NAME":"django.contrib.auth.password_validation.NumericPasswordValidator"}]
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR/"staticfiles"
STORAGES = {"default":{"BACKEND":"django.core.files.storage.FileSystemStorage"},"staticfiles":{"BACKEND":"whitenoise.storage.CompressedStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = HOSTED
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO","https") if HOSTED else None
SECURE_CONTENT_TYPE_NOSNIFF = True
# Same-origin form submissions must retain their origin/referrer for Django CSRF.
# Never disclose the referrer to another origin.
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024*1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 3*1024*1024
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
DATA_UPLOAD_MAX_NUMBER_FILES = 2

