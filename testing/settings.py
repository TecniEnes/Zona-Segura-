# SPDX-License-Identifier: MIT
# Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM
"""
Django settings for testing project — Zona Segura v2.

Configurado para la app nueva "michoacan" (mapa coroplético) y
PostgreSQL corriendo en la EC2. Las credenciales se leen desde
variables de entorno (archivo .env en la raíz del proyecto).
"""

import os
from pathlib import Path

# Carga de variables del archivo .env (si existe).
# python-dotenv es opcional: si no está instalado, simplemente
# se ignoran las variables de .env y se usan los valores del entorno.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Ruta raíz del proyecto.
BASE_DIR = Path(__file__).resolve().parent.parent

# --- Seguridad ---
# La SECRET_KEY se lee del entorno; el valor por defecto es para desarrollo
# local solamente. En la EC2 SIEMPRE debe venir de .env.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-9s5=(3e5t$m7dlwyow$!xo&$0#0@=f8n$ihne)89i+2c59f%yf",
)

# DEBUG=True en local; en la EC2 se pone DEBUG=False vía .env.
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"

# Hosts permitidos: las IPs/hosts de las EC2 del equipo + localhost.
# En cada EC2 se puede agregar la IP propia vía la variable DJANGO_ALLOWED_HOSTS
# del .env (lista separada por comas). Si la var no está, usa los defaults.
_extra_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "").strip()
ALLOWED_HOSTS = [
    # EC2 del equipo (Humberto)
    "3.210.28.15",
    "ec2-3-210-28-15.compute-1.amazonaws.com",
    # EC2 personal de Yair (us-east-2) — Elastic IP fija
    "3.134.138.142",
    "ec2-3-134-138-142.us-east-2.compute.amazonaws.com",
    # Desarrollo
    "127.0.0.1",
    "localhost",
] + [h.strip() for h in _extra_hosts.split(",") if h.strip()]

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # --- App del proyecto ---
    'michoacan',   # mapa coroplético de delitos (nacional + Michoacán)
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # WhiteNoise sirve los archivos estáticos directamente desde gunicorn
    # cuando DEBUG=False, sin necesidad de nginx. Debe ir justo después
    # del SecurityMiddleware.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'testing.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # templates/ a nivel proyecto: para base.html compartido entre apps.
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'testing.wsgi.application'


# Database
# https://docs.djangoproject.com/en/4.2/ref/settings/#databases

# --- Base de datos: PostgreSQL en la EC2 ---
# Las credenciales viajan en .env (NO en el repo).
# Para correr en local sin Postgres: setear DB_ENGINE=sqlite en .env y
# Django caerá al archivo db.sqlite3 (útil para desarrollo aislado).
if os.environ.get("DB_ENGINE", "postgres") == "sqlite":
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME', 'zona_segura'),
            'USER': os.environ.get('DB_USER', 'zona_segura_user'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
        }
    }


# Password validation
# https://docs.djangoproject.com/en/4.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/4.2/topics/i18n/

LANGUAGE_CODE = 'es-mx'

TIME_ZONE = 'America/Mexico_City'

USE_I18N = True

USE_TZ = True


# --- Archivos estáticos ---
# STATIC_URL: prefijo en las URLs (ej. /static/michoacan/js/mapa.js).
# STATIC_ROOT: carpeta donde collectstatic junta todo al desplegar.
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Default primary key field type
# https://docs.djangoproject.com/en/4.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
