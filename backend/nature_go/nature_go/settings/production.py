from .base import *
import os
from django.db.backends.signals import connection_created

STATIC_ROOT = '/var/www/nature-go/static/'
MEDIA_ROOT = '/var/www/nature-go/media/'

SECRET_KEY = os.environ['SECRET_KEY']

ALLOWED_HOSTS = ['nature-go.edouardleurent.com', 'edouardleurent.com']
DEBUG = os.environ.get('DJANGO_DEBUG', 'False').lower() == 'true'

X_FRAME_OPTIONS = 'DENY'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_TRUSTED_ORIGINS = [
    'https://nature-go.edouardleurent.com',
    'https://edouardleurent.com',
]
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        **REST_FRAMEWORK.get('DEFAULT_THROTTLE_RATES', {}),
        'anon': '60/minute',
        'user': '300/minute',
        'ai_generation': '120/hour',
        'auth_login': '10/minute',
        'auth_register': '10/hour',
    },
}


# Database
# https://docs.djangoproject.com/en/3.2/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': '/var/www/nature-go/nature-go.db',
        'OPTIONS': {
            'timeout': 20,
        },
    }
}


def _configure_sqlite_connection(sender, connection, **kwargs):
    if connection.vendor == 'sqlite':
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA journal_mode=WAL;')
            cursor.execute('PRAGMA synchronous=NORMAL;')
            cursor.execute('PRAGMA busy_timeout=20000;')


connection_created.connect(
    _configure_sqlite_connection,
    dispatch_uid='nature_go_sqlite_wal_config',
)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'default': {
            'format': '[%(asctime)s] %(levelname)s: '
                      '%(message)s',
        }
    },
    'handlers': {
        'file': {
            'class': 'logging.handlers.'
                     'TimedRotatingFileHandler',
            'filename': '/var/www/nature-go/log/'
                        'nature-go.log',
            'when': 'midnight',
            'backupCount': 60,
            'formatter': 'default',
        },
    },
    'root': {
        'handlers': ['file'],
        'level': 'INFO',
    },
}

CORS_ALLOWED_ORIGINS = [
    'https://nature-go.edouardleurent.com',
    'https://edouardleurent.com',
]