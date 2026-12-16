import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from django.conf import settings

DISCORD_CALLBACK_PATH = "/conta/discord/retorno/"
DISCORD_LOCAL_CALLBACK = "http://127.0.0.1:8077" + DISCORD_CALLBACK_PATH
_KEYS = ("CLIENT_ID","CLIENT_SECRET","GUILD_ID","REDIRECT_URI","INVITE_URL")
SNOWFLAKE = re.compile(r"[1-9][0-9]{16,19}")

@dataclass(frozen=True, repr=False)
class DiscordConfig:
    client_id: str
    client_secret: str
    guild_id: str
    redirect_uri: str
    invite_url: str
    local_pkce_only: bool = False

    @property
    def origin(self):
        u = urlsplit(self.redirect_uri)
        return f"{u.scheme}://{u.netloc}"

def local_config_path():
    folder = os.getenv("LOCALAPPDATA")
    return Path(folder) / "LegendaryzNetwork" / "discord-oauth.json" if folder and Path(folder).is_absolute() else None

def _redirect_is_allowed(value, allow_loopback):
    if not value.isascii() or any(ord(c) <= 32 for c in value) or "\\" in value:
        return False
    try:
        u = urlsplit(value)
        port = u.port
    except ValueError:
        return False
    fixed = bool(u.hostname and not u.username and not u.password and u.path == DISCORD_CALLBACK_PATH and not u.query and not u.fragment and "?" not in value and "#" not in value)
    local = allow_loopback and u.hostname in {"127.0.0.1","localhost","::1"} and port is not None and u.scheme=="http"
    return fixed and (u.scheme=="https" or local)

def valid_invite(s):
    if re.fullmatch(r"https://(?:discord\.gg/|discord\.com/invite/)[A-Za-z0-9_-]{2,64}/?",s):
        return s
    return ""

def build_config(raw, *, allow_loopback):
    def entry(k):
        value=raw.get(k,"")
        return value.strip() if isinstance(value,str) else ""
    client_id,secret,guild,redirect,invite=map(entry,_KEYS)
    if not (SNOWFLAKE.fullmatch(client_id) and SNOWFLAKE.fullmatch(guild)):
        raise ValueError("O ID do aplicativo e o ID do servidor devem ter de 17 a 20 dígitos.")
    local_pkce_only = entry("LOCAL_PKCE_ONLY") == "1"
    if local_pkce_only:
        if secret or not allow_loopback or redirect != DISCORD_LOCAL_CALLBACK:
            raise ValueError("Modo PKCE sem segredo permitido somente no endereco local.")
    elif not (16<=len(secret)<=256 and secret.isascii() and not any(c.isspace() for c in secret)):
        raise ValueError("Informe o Client Secret do aplicativo no terminal.")
    if not _redirect_is_allowed(redirect,allow_loopback):
        raise ValueError("A URL de retorno deve terminar em /conta/discord/retorno/ e usar HTTPS fora do ambiente local.")
    if invite and not valid_invite(invite):
        raise ValueError("Use um convite em https://discord.gg/... ou https://discord.com/invite/...")
    return DiscordConfig(client_id,secret,guild,redirect,valid_invite(invite),local_pkce_only)

def get_config():
    env={k:os.environ.get("DISCORD_"+k,"") for k in _KEYS}
    if any(env[k] for k in _KEYS[:-1]):
        raw=env
    elif settings.DEBUG:
        path=local_config_path()
        if not path:
            return None
        try:
            if path.stat().st_size>8192:
                return None
            raw=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            return None
        if not isinstance(raw,dict):
            return None
        if env["INVITE_URL"]:
            raw["INVITE_URL"]=env["INVITE_URL"]
    else:
        return None
    try:
        return build_config(raw,allow_loopback=settings.DEBUG)
    except ValueError:
        return None

def invite_url():
    external=valid_invite(os.environ.get("DISCORD_INVITE_URL","").strip())
    if external:
        return external
    cfg=get_config()
    return cfg.invite_url if cfg else ""
