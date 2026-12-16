"""Public Discord aggregates; no bot token, identities or message access."""
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from django.core.cache import cache
from customers.discord_config import SNOWFLAKE, get_config, invite_url, valid_invite
from .mercado_pago import NoRedirect

DEFAULT_GUILD = "993361386816163840"
API = "https://discord.com/api/v10"


def guild_id():
    config = get_config()
    return config.guild_id if config else DEFAULT_GUILD


def _read(path):
    try:
        request = Request(API + path, headers={"Accept": "application/json", "User-Agent": "Legendaryz Community Dashboard/1.0"})
        with build_opener(NoRedirect()).open(request, timeout=2.5) as response:
            raw = response.read(196609)
        value = json.loads(raw) if len(raw) <= 196608 else None
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def _number(value):
    return value if type(value) is int and 0 <= value <= 100000000 else None


def _invite_data(link, guild):
    if not valid_invite(link):
        return {}
    code = urlsplit(link).path.rstrip("/").rsplit("/", 1)[-1]
    result = _read(f"/invites/{code}?with_counts=true")
    server = result.get("guild")
    return result if isinstance(server, dict) and server.get("id") == guild else {}


def community():
    guild = guild_id()
    configured_invite = invite_url()
    fallback = {"online": None, "members": None, "invite": ""}
    if not SNOWFLAKE.fullmatch(guild):
        return fallback
    key = "lgz:discord-community:v1:" + guild + ":" + configured_invite
    stored = cache.get(key)
    if stored is not None:
        return stored
    result = fallback.copy()
    # The official widget is public. Do not store or display members/channels from its response.
    widget = _read(f"/guilds/{guild}/widget.json")
    if widget.get("id") == guild:
        result["online"] = _number(widget.get("presence_count"))
    for candidate in (configured_invite, widget.get("instant_invite") or ""):
        if not isinstance(candidate, str):
            continue
        invite = _invite_data(candidate, guild)
        if not invite:
            continue
        result["invite"] = candidate
        result["members"] = _number(invite.get("approximate_member_count"))
        if result["online"] is None:
            result["online"] = _number(invite.get("approximate_presence_count"))
        break
    cache.set(key, result, timeout=75)
    return result
