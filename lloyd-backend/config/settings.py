"""Django settings for the Lloyd backend (FinAll hackathon)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


# Securite
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")


# Applications
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Tiers
    "rest_framework",
    "drf_spectacular",
    "django_filters",
    "corsheaders",
    # Projet
    "accounts",
    "offers",
    "matching",
    "subscriptions",
    "claims",
    "analytics",
    "tools",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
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
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Base de donnees : MariaDB (moteur Django "mysql", compatible MariaDB)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ["DB_NAME"],
        "USER": os.environ["DB_USER"],
        "PASSWORD": os.environ["DB_PASSWORD"],
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
        "TEST": {
            "CHARSET": "utf8mb4",
            "COLLATION": "utf8mb4_unicode_ci",
        },
    }
}


# Utilisateur personnalise (doit exister avant la premiere migration)
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Langue et fuseau horaire
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Tunis"
USE_I18N = True
USE_TZ = True


# Fichiers statiques
STATIC_URL = "static/"

# Fichiers envoyes (photos des sinistres de demonstration)
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# CORS (front et chatbot)
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")


# Django REST Framework
REST_FRAMEWORK = {
    # Demo sans authentification : l'API est publique. Aucune classe
    # d'authentification, donc pas de controle CSRF sur les POST de l'API.
    # Django Admin garde sa propre connexion par session (modele User).
    "DEFAULT_AUTHENTICATION_CLASSES": (),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.AllowAny",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}


# Documentation OpenAPI
SPECTACULAR_SETTINGS = {
    "TITLE": "FinAll Assurance API",
    "DESCRIPTION": (
        "Catalogue de l'assurance et de la micro-assurance en Tunisie : compagnies, produits, agences, "
        "recommandation explicable, demandes de contact, parcours de démonstration et KPI d'inclusion. "
        "Les endpoints /api/tools/ sont destinés au chatbot (function calling). Aucun prix n'est publié par les compagnies."
    ),
    "VERSION": "1.0.0",
    "ENUM_NAME_OVERRIDES": {
        "DataStatusEnum": "offers.models.Status",
        "ContactRequestStatusEnum": "subscriptions.models.ContactRequest.Status",
        "DemoClaimStatusEnum": "claims.models.DemoClaim.Status",
        "DemoContractStatusEnum": "subscriptions.models.DemoContract.Status",
    },
    "SERVE_INCLUDE_SCHEMA": False,
}
