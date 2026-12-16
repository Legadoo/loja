"""Perfil explícito para publicar somente a vitrine com HTTPS e PostgreSQL."""
import os

from django.core.exceptions import ImproperlyConfigured
from .publication import publication_checks, LOOPBACK

_problems = publication_checks(os.environ)
if _problems:
    raise ImproperlyConfigured("Publicação bloqueada: " + " ".join(_problems))

from .settings import *  # noqa: E402,F403 (após validação, sem fallback SQLite)

_public_host = os.environ["DJANGO_PUBLIC_HOST"].strip().lower()
ALLOWED_HOSTS = [_public_host]
CSRF_TRUSTED_ORIGINS = [f"https://{_public_host}"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if os.getenv("DJANGO_TRUST_TLS_PROXY") == "1" else None
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATABASES["default"]["OPTIONS"] = {"sslmode": os.getenv("PGSSLMODE",
    "disable" if os.environ["PGHOST"].strip() in LOOPBACK else "verify-full")}
