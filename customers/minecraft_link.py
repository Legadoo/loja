import json
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError, OperationalError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from .discord_config import get_config
from .minecraft_config import bridge_key
from .models import DiscordCustomer, MinecraftLink, MinecraftLinkCode

CUSTOMER_SESSION = "lgz_discord_customer"
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE = re.compile(rf"[{ALPHABET}]{{5}}-[{ALPHABET}]{{5}}", re.ASCII)
PLAYER = re.compile(r"[A-Za-z0-9_]{3,16}", re.ASCII)
CODE_LIFETIME = timedelta(minutes=10)
RECENT_DISCORD = timedelta(minutes=15)
ISSUE_PAUSE = timedelta(seconds=8)
LOOPBACK = {"127.0.0.1","::1"}

def minecraft_login_required():
    return getattr(settings, "LGZ_MINECRAFT_LOGIN_REQUIRED", False) is True


def _get_customer(request):
    pk = request.session.get(CUSTOMER_SESSION)
    if type(pk) is not int:
        return None
    query = DiscordCustomer.objects.filter(pk=pk)
    if minecraft_login_required():
        link_id = request.session.get("lgz_minecraft_login_link")
        query = query.filter(minecraft_link__pk=link_id) if type(link_id) is int else query.none()
    customer = query.first()
    if customer is None:
        request.session.pop(CUSTOMER_SESSION, None)
        request.session.pop("lgz_minecraft_login_link", None)
    return customer

def _discord_ok(customer, cfg, now):
    return bool(customer and cfg and customer.guild_id==cfg.guild_id
        and customer.membership==DiscordCustomer.Membership.VERIFIED
        and customer.checked_at and timedelta(0)<=now-customer.checked_at<=RECENT_DISCORD)

def _digest(code):
    return salted_hmac("legendaryz.minecraft.link-code.v1", code, algorithm="sha256").hexdigest()

def _new_code():
    raw="".join(secrets.choice(ALPHABET) for _ in range(10))
    return raw[:5]+"-"+raw[5:]

def _display(request, customer, *, code=None, message=None, status=200):
    cfg=get_config()
    profile=MinecraftLink.objects.filter(customer=customer).first() if customer else None
    context={
        "customer":customer,"minecraft":profile,"code":code,"message":message,
        "discord_ok":_discord_ok(customer,cfg,timezone.now()), "bridge_ready":bool(bridge_key()),
    }
    response=render(request,"customers/minecraft.html",context,status=status)
    response["Referrer-Policy"]="same-origin"
    return response

@never_cache
@require_GET
def page(request):
    if minecraft_login_required():
        raise Http404
    return _display(request,_get_customer(request))

@never_cache
@csrf_protect
@require_POST
@sensitive_variables("code")
def issue(request):
    if minecraft_login_required():
        raise Http404
    customer=_get_customer(request)
    now=timezone.now()
    cfg=get_config()
    if not _discord_ok(customer,cfg,now):
        return _display(request,customer,message="Confirme sua participação no servidor pelo Discord antes de gerar o código.",status=403)
    if not bridge_key():
        return _display(request,customer,message="A ponte do servidor Minecraft ainda não está configurada.",status=503)
    code=None
    try:
        with transaction.atomic():
            customer=DiscordCustomer.objects.select_for_update().get(pk=customer.pk)
            if not _discord_ok(customer,cfg,now):
                return _display(request,customer,message="Atualize a verificação do Discord.",status=403)
            if MinecraftLink.objects.filter(customer=customer).exists():
                return _display(request,customer,message="Este jogador já está vinculado. Nenhum vínculo foi alterado.",status=409)
            last=MinecraftLinkCode.objects.filter(customer=customer).first()
            if last and now-last.issued_at<ISSUE_PAUSE:
                return _display(request,customer,message="Aguarde alguns segundos antes de gerar outro código.",status=429)
            code=_new_code()
            MinecraftLinkCode.objects.update_or_create(customer=customer,defaults={
                "digest":_digest(code),"issued_at":now,"expires_at":now+CODE_LIFETIME,"used_at":None,
            })
    except (IntegrityError,OperationalError):
        return _display(request,customer,message="Não foi possível emitir o código agora. Tente em instantes.",status=503)
    return _display(request,customer,code=code)

def _result(error=None, status=200):
    return JsonResponse({"ok":error is None, **({"error":error} if error else {})},status=status)

def _safe_transport(request):
    if request.is_secure():
        return True
    return bool(settings.DEBUG and request.META.get("REMOTE_ADDR") in LOOPBACK
        and urlsplit("http://"+request.get_host()).hostname in {"localhost",*LOOPBACK})

@never_cache
@csrf_exempt
@require_POST
@sensitive_variables("key","provided","body","code")
def redeem(request):
    if minecraft_login_required():
        raise Http404
    if not _safe_transport(request):
        return _result("secure_transport_required",403)
    key=bridge_key()
    provided=request.headers.get("Authorization","")
    if not key or len(provided)>140 or not constant_time_compare(provided,"Bearer "+key):
        return _result("unauthorized_server",401)
    if request.content_type!="application/json":
        return _result("invalid_request",400)
    try:
        size=int(request.META.get("CONTENT_LENGTH") or 0)
        if size<1 or size>2048:
            return _result("invalid_request",400)
        body=json.loads(request.body)
        if not isinstance(body,dict) or set(body)!={"code","player_uuid","nickname"}:
            return _result("invalid_request",400)
        code,nick,raw_uuid=body["code"],body["nickname"],body["player_uuid"]
        if not isinstance(code,str) or not CODE.fullmatch(code) or not isinstance(nick,str) or not PLAYER.fullmatch(nick):
            return _result("invalid_request",400)
        if not isinstance(raw_uuid,str) or len(raw_uuid)!=36:
            return _result("invalid_request",400)
        uid=UUID(raw_uuid)
        if uid.int==0 or str(uid)!=raw_uuid.lower():
            return _result("invalid_request",400)
    except (UnicodeError,ValueError,RequestDataTooBig):
        return _result("invalid_request",400)
    digest=_digest(code)
    record=MinecraftLinkCode.objects.filter(digest=digest).values_list("customer_id",flat=True).first()
    if record is None:
        return _result("invalid_or_expired",404)
    cfg=get_config()
    now=timezone.now()
    try:
        with transaction.atomic():
            customer=DiscordCustomer.objects.select_for_update().filter(pk=record).first()
            if not customer:
                return _result("invalid_or_expired",404)
            challenge=MinecraftLinkCode.objects.select_for_update().filter(customer=customer,digest=digest,used_at__isnull=True,expires_at__gt=now).first()
            if not challenge:
                return _result("invalid_or_expired",404)
            if not _discord_ok(customer,cfg,now):
                return _result("refresh_discord",403)
            if MinecraftLink.objects.filter(customer=customer).exists():
                return _result("already_linked",409)
            if MinecraftLink.objects.filter(player_uuid=uid).exists() or MinecraftLink.objects.filter(player_name__iexact=nick).exists():
                return _result("player_already_linked",409)
            consumed=MinecraftLinkCode.objects.filter(pk=challenge.pk,digest=digest,used_at__isnull=True,expires_at__gt=now).update(used_at=now)
            if consumed!=1:
                return _result("invalid_or_expired",404)
            MinecraftLink.objects.create(customer=customer,player_uuid=uid,player_name=nick,verified_at=now)
    except IntegrityError:
        return _result("player_already_linked",409)
    except OperationalError:
        return _result("temporary_failure",503)
    return _result()
