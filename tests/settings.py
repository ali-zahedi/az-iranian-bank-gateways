SECRET_KEY = "test-secret-key-for-az-iranian-bank-gateways"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "azbankgateways",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

ROOT_URLCONF = "tests.urls"
USE_TZ = True
TIME_ZONE = "Asia/Tehran"

AZ_IRANIAN_BANK_GATEWAYS = {
    "GATEWAYS": {},
    "DEFAULT": "ZARINPAL",
    "CURRENCY": "IRR",
}
