import base64
import hashlib
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from .discord_config import SNOWFLAKE

ISSUER = "https://discord.com"
AUTHORIZE_URL = ISSUER + "/oauth2/authorize"
TOKEN_URL = ISSUER + "/api/oauth2/token"
API = ISSUER + "/api/v10"
SCOPES = ("identify","guilds.members.read")
MAX_JSON = 262144

class DiscordError(Exception):
    def __init__(self, status=None, code=None):
        self.status = status
        self.code = code
        super().__init__("Não foi possível confirmar a resposta do Discord.")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

_client=build_opener(NoRedirect())

def make_authorize_url(cfg, state, verifier):
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    return AUTHORIZE_URL+"?"+urlencode({
        "response_type":"code","client_id":cfg.client_id,"redirect_uri":cfg.redirect_uri,
        "scope":" ".join(SCOPES),"state":state,"code_challenge":challenge,"code_challenge_method":"S256",
    })

def _read(response):
    buf=response.read(MAX_JSON+1)
    if len(buf)>MAX_JSON:
        raise DiscordError()
    try:
        data=json.loads(buf)
    except (UnicodeError, ValueError) as e:
        raise DiscordError() from None
    if not isinstance(data,dict):
        raise DiscordError()
    return data

def _request(url, *, fields=None, authorization=None):
    headers={"Accept":"application/json","User-Agent":"LegendaryzNetwork/0.2"}
    if authorization:
        headers["Authorization"]=authorization
    data=None
    if fields is not None:
        data=urlencode(fields).encode("ascii")
        headers["Content-Type"]="application/x-www-form-urlencoded"
    request=Request(url,data=data,headers=headers)
    try:
        with _client.open(request,timeout=6) as response:
            return _read(response)
    except HTTPError as err:
        with err:
            try:
                code=_read(err).get("code")
            except (DiscordError,OSError):
                code=None
        raise DiscordError(err.code,code) from None
    except (URLError,OSError,ValueError):
        raise DiscordError() from None

def exchange_code(cfg, code, verifier):
    fields={"grant_type":"authorization_code","code":code,"redirect_uri":cfg.redirect_uri,"code_verifier":verifier}
    if cfg.local_pkce_only:
        reply=_request(TOKEN_URL,fields=fields | {"client_id":cfg.client_id})
    else:
        basic=base64.b64encode(f"{cfg.client_id}:{cfg.client_secret}".encode("ascii")).decode("ascii")
        reply=_request(TOKEN_URL,fields=fields,authorization="Basic "+basic)
    token=reply.get("access_token")
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,2048}",token):
        raise DiscordError()
    token_type=reply.get("token_type")
    scopes=reply.get("scope","")
    if not isinstance(token_type,str) or token_type.lower()!="bearer" or not isinstance(scopes,str) or not set(SCOPES).issubset(scopes.split()):
        raise DiscordError()
    return token

def current_user(token):
    user=_request(API+"/users/@me",authorization="Bearer "+token)
    uid,user_name=user.get("id"),user.get("username")
    if not isinstance(uid,str) or not SNOWFLAKE.fullmatch(uid) or not isinstance(user_name,str) or not user_name.strip() or len(user_name)>64:
        raise DiscordError()
    name=user.get("global_name")
    avatar=user.get("avatar")
    return {
        "discord_id":uid,"username":user_name,
        "display_name":name[:100] if isinstance(name,str) else "",
        "avatar_hash":avatar if isinstance(avatar,str) and re.fullmatch(r"(?:a_)?[a-f0-9]{32}",avatar) else "",
    }

def membership(token,guild_id):
    if not SNOWFLAKE.fullmatch(guild_id):
        raise DiscordError()
    try:
        row=_request(API+f"/users/@me/guilds/{guild_id}/member",authorization="Bearer "+token)
    except DiscordError as err:
        if err.status==404 and err.code==10007:
            return "outside"
        raise
    if not isinstance(row.get("roles"),list) or not isinstance(row.get("joined_at"),str) or not isinstance(row.get("pending",False),bool):
        raise DiscordError()
    return "pending" if row.get("pending") is True else "member"
