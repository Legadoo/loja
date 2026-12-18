import secrets
import time
from datetime import timedelta
from urllib.parse import urlsplit

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from . import provider
from .discord_config import get_config, invite_url
from .models import DiscordCustomer, MinecraftLink
from .minecraft_link import _get_customer, minecraft_login_required

_FLOW = "lgz_discord_oauth"
_CUSTOMER = "lgz_discord_customer"
_FLOW_TTL_SECONDS = 600
_STATUS_FRESH_FOR = timedelta(minutes=15)

def _same_origin(request,cfg):
    expected=urlsplit(cfg.redirect_uri)
    current=urlsplit(request.scheme+"://"+request.get_host())
    default_ports={"http":80,"https":443}
    return (current.scheme,current.hostname,current.port or default_ports.get(current.scheme))==(
        expected.scheme,expected.hostname,expected.port or default_ports.get(expected.scheme)
    )

def _privacy(response,policy="no-referrer"):
    response["Referrer-Policy"]=policy
    return response

def _go_account():
    return _privacy(redirect("customer:home"))

@never_cache
@require_GET
def account(request):
    cfg=get_config()
    customer=_get_customer(request)
    ready_here=bool(cfg and _same_origin(request,cfg))
    stale=True
    if customer and cfg and customer.guild_id==cfg.guild_id and customer.checked_at:
        stale=timezone.now()-customer.checked_at>_STATUS_FRESH_FOR
    status=customer.membership if customer and not stale else DiscordCustomer.Membership.UNKNOWN
    needs_check=bool(customer and stale)
    return _privacy(render(request,"customers/account.html",{
        "customer":customer,"membership":status,"needs_check":needs_check,"minecraft_required":minecraft_login_required(),
        "configured":bool(cfg),"ready_here":ready_here,
        "canonical_account":cfg.origin+reverse("customer:home") if cfg and not ready_here else "",
        "discord_invite":invite_url(),
    }),policy="same-origin")

@never_cache
@require_POST
@csrf_protect
def start(request):
    cfg=get_config()
    if not cfg or not _same_origin(request,cfg):
        messages.info(request,"Abra a área do cliente no endereço configurado para iniciar o login do Discord.")
        return _go_account()
    state=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(64)
    request.session[_FLOW]={"state":state,"verifier":verifier,"at":int(time.time()),"client":cfg.client_id,"guild":cfg.guild_id,
                            "resume_checkout": request.POST.get("checkout") == "1" and bool(request.session.get("lgz_checkout_cart"))}
    return _privacy(HttpResponseRedirect(provider.make_authorize_url(cfg,state,verifier)))

@sensitive_variables("token", "codes", "states", "flow")
@never_cache
@require_GET
def callback(request):
    cfg=get_config()
    flow=request.session.get(_FLOW)
    states=request.GET.getlist("state")
    if not cfg or not _same_origin(request,cfg) or not isinstance(flow,dict) or len(states)!=1:
        messages.error(request,"Não foi possível validar esse retorno. Inicie o login novamente pela loja.")
        return _go_account()
    issued=flow.get("at")
    valid=(isinstance(issued,int) and 0<=time.time()-issued<_FLOW_TTL_SECONDS
           and flow.get("client")==cfg.client_id and flow.get("guild")==cfg.guild_id
           and isinstance(flow.get("state"),str) and isinstance(flow.get("verifier"),str)
           and len(states[0])<=128 and constant_time_compare(states[0],flow["state"]))
    if not valid:
        messages.error(request,"O retorno não pertence a este login ou o tempo expirou. Tente novamente.")
        return _go_account()
    request.session.pop(_FLOW,None)
    iss=request.GET.getlist("iss")
    if iss!=[provider.ISSUER]:
        messages.error(request,"O retorno não foi identificado como sendo do Discord.")
        return _go_account()
    codes=request.GET.getlist("code")
    if request.GET.get("error") or len(codes)!=1 or not 1<=len(codes[0])<=2048:
        messages.info(request,"A autorização não foi concluída. Sua conta não foi alterada.")
        return _go_account()
    try:
        token=provider.exchange_code(cfg,codes[0],flow["verifier"])
        profile=provider.current_user(token)
    except provider.DiscordError:
        messages.error(request,"Não consegui vincular a conta pelo Discord agora. Tente novamente.")
        return _go_account()
    try:
        status=provider.membership(token,cfg.guild_id)
    except provider.DiscordError:
        status=DiscordCustomer.Membership.UNKNOWN
    customer,_=DiscordCustomer.objects.update_or_create(
        discord_id=profile["discord_id"],
        defaults={k:v for k,v in profile.items() if k!="discord_id"} | {
            "guild_id":cfg.guild_id,"membership":status,"checked_at":timezone.now(),
        },
    )
    request.session.pop("lgz_minecraft_login_link", None)
    link_id = (MinecraftLink.objects.filter(customer=customer).values_list("pk", flat=True).first()
               if minecraft_login_required() else None)
    if minecraft_login_required() and (status != DiscordCustomer.Membership.VERIFIED or link_id is None):
        request.session.pop(_CUSTOMER, None)
        request.session.cycle_key()
        if status == DiscordCustomer.Membership.VERIFIED:
            messages.info(request, "Entre com o mesmo Discord vinculado ao seu jogador na Legendaryz Network.")
        else:
            messages.info(request, "Não foi possível confirmar sua participação na Legendaryz Network.")
        return _go_account()
    request.session.cycle_key()
    request.session[_CUSTOMER]=customer.pk
    if link_id is not None:
        request.session["lgz_minecraft_login_link"]=link_id
    if status==DiscordCustomer.Membership.VERIFIED:
        messages.success(request,"Discord vinculado e participação no servidor confirmada.")
    elif status==DiscordCustomer.Membership.UNKNOWN:
        messages.warning(request,"Conta vinculada, mas não foi possível conferir o servidor agora.")
    if flow.get("resume_checkout") and status == DiscordCustomer.Membership.VERIFIED:
        return _privacy(redirect("checkout_review"))
    return _go_account()

@never_cache
@require_POST
@csrf_protect
def signout(request):
    needed=any(k in request.session for k in (_CUSTOMER,_FLOW))
    request.session.pop(_CUSTOMER,None)
    request.session.pop("lgz_minecraft_login_link",None)
    request.session.pop(_FLOW,None)
    request.session.pop("lgz_checkout_cart",None)
    request.session.pop("lgz_checkout_receipt",None)
    if needed:
        request.session.cycle_key()
        messages.success(request,"Você saiu da área do cliente.")
    return _go_account()
