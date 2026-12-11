"""Django settings for Weather-Aware Truck Routing Platform."""

import os
from pathlib import Path
import sys

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from repo root or backend directory if present
load_dotenv(BASE_DIR.parent / '.env')
load_dotenv(BASE_DIR / '.env')

DEBUG = os.getenv('DJANGO_DEBUG', 'False').lower() in {'1', 'true', 'yes'}

_IS_TEST_OR_COLLECTSTATIC = any(cmd in sys.argv for cmd in ('test', 'collectstatic'))
_RAW_SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', '').strip()
if _RAW_SECRET_KEY:
    SECRET_KEY = _RAW_SECRET_KEY
elif DEBUG or _IS_TEST_OR_COLLECTSTATIC:
    SECRET_KEY = 'django-insecure-dev-only-key-change-in-production'
else:
    raise ImproperlyConfigured(
        'DJANGO_SECRET_KEY environment variable must be set when DEBUG is False.'
    )

RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
_ENV_ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv(
        'DJANGO_ALLOWED_HOSTS',
        'localhost,127.0.0.1,weather-aware-truck-routing-platform.onrender.com',
    ).split(',')
    if h.strip() and h.strip() != '*'
]
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in _ENV_ALLOWED_HOSTS:
    _ENV_ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
ALLOWED_HOSTS = list(dict.fromkeys(_ENV_ALLOWED_HOSTS))

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'rest_framework',
    'common',
    'routing',
    'weather',
    'risk',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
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
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(DATABASE_URL, conn_max_age=600)
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

if _IS_TEST_OR_COLLECTSTATIC:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'weather-truck-routing-cache',
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
            'LOCATION': 'weather_cache_table',
        }
    }

_DEFAULT_DEV_ORIGINS = [
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]
_ENV_CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv('CORS_ALLOWED_ORIGINS', '').split(',')
    if origin.strip() and origin.strip() != '*'
]
CORS_ALLOWED_ORIGINS = list(dict.fromkeys([*_ENV_CORS_ORIGINS, *_DEFAULT_DEV_ORIGINS]))

_ENV_CSRF_ORIGINS = [
    origin.strip()
    for origin in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
_DEFAULT_CSRF_ORIGINS = [
    'https://weather-aware-truck-routing-platform.onrender.com',
    *_DEFAULT_DEV_ORIGINS,
]
if RENDER_EXTERNAL_HOSTNAME:
    _DEFAULT_CSRF_ORIGINS.append(f'https://{RENDER_EXTERNAL_HOSTNAME}')
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys([*_ENV_CSRF_ORIGINS, *_DEFAULT_CSRF_ORIGINS]))

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'EXCEPTION_HANDLER': 'common.exceptions.custom_exception_handler',
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# External service configuration
OSRM_BASE_URL = os.getenv('OSRM_BASE_URL', 'https://router.project-osrm.org').rstrip('/')
PHOTON_BASE_URL = os.getenv('PHOTON_BASE_URL', 'https://photon.komoot.io/api').rstrip('/')
NOMINATIM_BASE_URL = os.getenv('NOMINATIM_BASE_URL', 'https://nominatim.openstreetmap.org').rstrip('/')
OPEN_METEO_BASE_URL = os.getenv('OPEN_METEO_BASE_URL', 'https://api.open-meteo.com/v1').rstrip('/')
OPENWEATHER_API_KEY = os.getenv('OPENWEATHER_API_KEY', '').strip()
OPENWEATHER_BASE_URL = os.getenv(
    'OPENWEATHER_BASE_URL',
    'https://api.openweathermap.org/data/3.0',
).rstrip('/')
EXTERNAL_API_TIMEOUT_SECONDS = float(os.getenv('EXTERNAL_API_TIMEOUT_SECONDS', '15'))
GEOCODING_USER_AGENT = os.getenv('GEOCODING_USER_AGENT', 'WeatherAwareTruckRouting/1.0')
WEATHER_CACHE_TTL_SECONDS = int(os.getenv('WEATHER_CACHE_TTL_SECONDS', '3600'))
GEOCODE_CACHE_TTL_SECONDS = int(os.getenv('GEOCODE_CACHE_TTL_SECONDS', '86400'))

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'structured': {
            'format': '%(asctime)s %(levelname)s [%(name)s] %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'structured',
        },
    },
    'loggers': {
        'common': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'routing': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'weather': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'risk': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.request': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
    },
}
