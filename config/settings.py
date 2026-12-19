"""
Django settings for Interlinking Astrology and Finance project.
"""

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    'SECRET_KEY',
    'django-insecure-astro-finance-research-dev-key-change-in-prod-2026',
)

_default_debug = 'False' if os.environ.get('VERCEL') else 'True'
DEBUG = os.environ.get('DEBUG', _default_debug).lower() in ('1', 'true', 'yes')

ALLOWED_HOSTS = os.environ.get(
    'ALLOWED_HOSTS',
    'localhost,127.0.0.1,.vercel.app,.now.sh,*',
).split(',')

CSRF_TRUSTED_ORIGINS = [
    'https://*.vercel.app',
    'http://127.0.0.1:8000',
    'http://localhost:8000',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts',
    'investors',
    'research',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'investors.context_processors.investor_dashboard_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

def _mysql_options(existing_options=None):
    options = dict(existing_options or {})
    options.setdefault('charset', 'utf8mb4')
    options.setdefault('init_command', "SET sql_mode='STRICT_TRANS_TABLES'")

    ssl_flag = None
    for key in ('ssl-mode', 'sslmode', 'ssl_mode'):
        if key in options:
            ssl_flag = str(options.pop(key)).strip().lower()
    env_ssl = os.environ.get('MYSQL_SSL', '').strip().lower()
    ssl_ca = os.environ.get('MYSQL_SSL_CA', '').strip()

    if ssl_ca:
        options['ssl'] = {'ca': ssl_ca}
    elif (ssl_flag and ssl_flag not in ('disabled', 'false', '0', 'off')) or env_ssl in (
        '1', 'true', 'yes', 'require', 'required'
    ):
        try:
            import certifi
            options['ssl'] = {'ca': certifi.where(), 'check_hostname': True}
        except ImportError:
            options['ssl'] = {'check_hostname': False}
    return options


# Pure MySQL database configuration (Local Laragon MySQL & Cloud MySQL on Vercel):
# 1. DATABASE_URL / MYSQL_URL (e.g. mysql://user:pass@host:port/dbname?ssl-mode=REQUIRED)
# 2. Or MYSQL_HOST, MYSQL_PORT, MYSQL_DATABASE, MYSQL_USER, MYSQL_PASSWORD env vars
#    (defaults to local Laragon MySQL: astrofinance @ 127.0.0.1:3306)
DATABASE_URL = (os.environ.get('DATABASE_URL') or os.environ.get('MYSQL_URL') or '').strip()
if DATABASE_URL.startswith('mysql+pymysql://'):
    DATABASE_URL = 'mysql://' + DATABASE_URL[len('mysql+pymysql://'):]

if DATABASE_URL:
    db_cfg = dj_database_url.parse(DATABASE_URL, conn_max_age=600)
    db_cfg['ENGINE'] = 'django.db.backends.mysql'
    db_cfg['OPTIONS'] = _mysql_options(db_cfg.get('OPTIONS'))
    DATABASES = {'default': db_cfg}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.environ.get('MYSQL_DATABASE', 'astrofinance'),
            'USER': os.environ.get('MYSQL_USER', 'root'),
            'PASSWORD': os.environ.get('MYSQL_PASSWORD', ''),
            'HOST': os.environ.get('MYSQL_HOST', '127.0.0.1'),
            'PORT': os.environ.get('e MYSQL_PORT', '3306'),
            'CONN_MAX_AGE': 600,
            'OPTIONS': _mysql_options(),
        }
    }

AUTH_USER_MODEL = 'accounts.AppUser'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

# Serverless-compatible signed cookies for sessions & messages
SESSION_ENGINE = 'django.contrib.sessions.backends.signed_cookies'
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # 30 days
MESSAGE_STORAGE = 'django.contrib.messages.storage.cookie.CookieStorage'

from django.contrib.messages import constants as message_constants

MESSAGE_TAGS = {
    message_constants.DEBUG: 'secondary',
    message_constants.INFO: 'info',
    message_constants.SUCCESS: 'success',
    message_constants.WARNING: 'warning',
    message_constants.ERROR: 'danger',
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}
WHITENOISE_USE_FINDERS = True

CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'
