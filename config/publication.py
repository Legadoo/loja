"""Configuração e verificações da fase pública de vitrine (sem vendas)."""
import re

DOMAIN = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
DISCORD_ID = re.compile(r"[1-9][0-9]{16,19}")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
PRIVATE_SWITCHES = (
    "LGZ_MP_TEST_ENABLED", "LGZ_MP_ORDERS_TEST_ENABLED", "LGZ_MP_LIVE_ENABLED",
    "LGZ_MP_TEST_ACCESS_TOKEN", "LGZ_MP_ORDERS_TEST_ACCESS_TOKEN", "LGZ_MP_LIVE_ACCESS_TOKEN",
    "MINECRAFT_LINK_KEY", "DISCORD_LOCAL_PKCE_ONLY",
)


def publication_checks(env):
    """Retorna só nomes de configurações e próximos passos; nunca valores privados."""
    host = env.get("DJANGO_PUBLIC_HOST", "").strip().lower()
    pg = env.get("PGHOST", "").strip()
    error = []
    if env.get("DJANGO_DEBUG") != "0":
        error.append("Defina DJANGO_DEBUG=0.")
    secret = env.get("DJANGO_SECRET_KEY", "")
    if (len(secret) < 50 or len(set(secret)) < 12 or secret.startswith("django-insecure-")
            or any(c.isspace() for c in secret)):
        error.append("Crie uma DJANGO_SECRET_KEY exclusiva para o servidor.")
    if not DOMAIN.fullmatch(host) or host.endswith((".localhost", ".test", ".invalid", ".local")):
        error.append("Defina DJANGO_PUBLIC_HOST como domínio público, sem protocolo, porta ou caminho.")
    if not all(env.get(k, "").strip() for k in ("PGHOST", "PGDATABASE", "PGUSER", "PGPASSWORD")):
        error.append("Configure um PostgreSQL separado: PGHOST, PGDATABASE, PGUSER e PGPASSWORD.")
    port = env.get("PGPORT", "5432")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        error.append("Informe uma PGPORT válida.")
    if pg and pg not in LOOPBACK and env.get("PGSSLMODE", "verify-full") != "verify-full":
        error.append("Para PostgreSQL remoto, exija PGSSLMODE=verify-full.")
    if pg in LOOPBACK and env.get("PGSSLMODE", "disable") not in {"disable", "verify-full"}:
        error.append("No banco local, use PGSSLMODE=disable ou verify-full.")
    for key in PRIVATE_SWITCHES:
        value = env.get(key, "").strip()
        is_switch = key.endswith(("_ENABLED", "_PKCE_ONLY"))
        if value and not (is_switch and value == "0"):
            error.append(f"Mantenha {key} desativada na publicação da vitrine.")
    if env.get("DJANGO_TRUST_TLS_PROXY", "0") not in {"0", "1"}:
        error.append("Use DJANGO_TRUST_TLS_PROXY=1 somente com proxy HTTPS configurado, ou 0.")
    return error


def discord_checks(env):
    """Pendências não impeditivas para vitrine pública sem login de cliente."""
    host = env.get("DJANGO_PUBLIC_HOST", "").strip().lower()
    callback = env.get("DISCORD_REDIRECT_URI", "")
    fields = ("DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET", "DISCORD_GUILD_ID", "DISCORD_REDIRECT_URI")
    if not any(env.get(k, "") for k in fields):
        return ["Discord público não configurado; a vitrine funciona, mas o login de cliente não."]
    secret = env.get("DISCORD_CLIENT_SECRET", "")
    if (not DOMAIN.fullmatch(host)
            or not all(DISCORD_ID.fullmatch(env.get(k, "")) for k in ("DISCORD_CLIENT_ID", "DISCORD_GUILD_ID"))
            or not 16 <= len(secret) <= 256 or not secret.isascii() or any(c.isspace() for c in secret)
            or callback != f"https://{host}/conta/discord/retorno/"):
        return ["Revise IDs, segredo do Discord e callback HTTPS no domínio da vitrine."]
    return []
