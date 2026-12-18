import json
import os
import re
from uuid import UUID, uuid4

from django.conf import settings
from django.core import signing
from django.db import transaction, OperationalError, IntegrityError
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from django.contrib import messages

from customers.discord_config import get_config
from customers.minecraft_link import _discord_ok, _get_customer
from customers.models import CustomerOrder, CustomerOrderItem, DiscordCustomer, MinecraftLink
from .models import Product
from . import mercado_pago, mercado_pago_orders, mercado_pago_live, live_checkout

CART = "lgz_checkout_cart"
RECEIPT = "lgz_checkout_receipt"
SALT = "lgz.checkout.quote.v1"
QUOTE_SECONDS = 600
SLUG = re.compile(r"[a-zA-Z0-9_-]{1,120}")


def test_mode(request):
    # Esta etapa jamais habilita checkout público ou de produção.
    if not settings.DEBUG or request.scheme != "http" or request.get_host() != "127.0.0.1:8077":
        return ""
    if mercado_pago_orders.requested():
        return mercado_pago_orders.MODE if mercado_pago_orders.configured() else ""
    if mercado_pago.configured():
        return "mp_test"
    return "local_test" if os.getenv("LGZ_STORE_LOCAL_SIMULATOR") == "1" else ""


def checkout_mode(request):
    return "mp_live" if live_checkout.enabled(request) else test_mode(request)


def storefront_checkout(request):
    mode = checkout_mode(request)
    return {"checkout_available": bool(mode), "live_checkout_available": mode == "mp_live"}


def _parse_cart(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise ValueError
    keys = set()
    for item in value:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError
        slug, qty = item
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or slug in keys or type(qty) is not int or not 1 <= qty <= 99:
            raise ValueError
        keys.add(slug)
    return value


def _catalog(cart, lock=False):
    query = Product.objects.filter(active=True, slug__in=[slug for slug, _ in cart]).order_by("pk")
    if lock:
        query = query.select_for_update()
    products = {p.slug: p for p in query}
    return [(products[slug], qty) for slug, qty in cart if slug in products]


def _snapshot(lines):
    return [[p.slug, p.name, qty, str(p.price)] for p, qty in lines]


def _total(lines):
    return sum(p.price * qty for p, qty in lines)


def _eligible(customer):
    return _discord_ok(customer, get_config(), timezone.now())


def _render_review(request, *, error="", status=200):
    mode = checkout_mode(request)
    if not mode:
        raise Http404
    cart = request.session.get(CART, [])
    if not cart:
        return redirect("catalog")
    customer = _get_customer(request)
    lines = _catalog(cart)
    total = _total(lines)
    eligible = _eligible(customer)
    available = len(lines) == len(cart) and 0 < total <= 9999999999
    quote = signing.dumps({"customer": customer.pk, "key": str(uuid4()), "lines": _snapshot(lines), "mode": mode}, salt=SALT, compress=True) if eligible and available else ""
    response = render(request, "shop/checkout.html", {
        "customer": customer, "eligible": eligible, "quote": quote,
        "lines": [{"name": p.name, "qty": q, "unit": "R$ " + Product._br(p.price), "subtotal": "R$ " + Product._br(p.price * q)} for p, q in lines],
        "unavailable": not available, "total": "R$ " + Product._br(total), "error": error, "mode": mode,
    }, status=status)
    response["Referrer-Policy"] = "same-origin"
    return response


@never_cache
@csrf_protect
@require_POST
def start(request):
    if not checkout_mode(request):
        raise Http404
    raw = request.POST.get("items", "")
    try:
        if len(raw) > 4000:
            raise ValueError
        request.session[CART] = _parse_cart(json.loads(raw))
    except (ValueError, RecursionError):
        return HttpResponseBadRequest("Carrinho inválido. Volte à loja e confira os itens.")
    return redirect("checkout_review")


@never_cache
@require_GET
def review(request):
    return _render_review(request)


@never_cache
@csrf_protect
@require_POST
def confirm(request):
    mode = checkout_mode(request)
    if not mode:
        raise Http404
    customer = _get_customer(request)
    if customer is None:
        return redirect("customer:home")
    raw = request.POST.get("quote", "")
    try:
        if not raw or len(raw) > 5000:
            raise ValueError
        quote = signing.loads(raw, salt=SALT, max_age=QUOTE_SECONDS)
        if quote["customer"] != customer.pk or quote["mode"] != mode:
            raise ValueError
        key = UUID(quote["key"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return _render_review(request, error="A revisão expirou. Confira o resumo e confirme novamente.", status=409)
    prior = CustomerOrder.objects.filter(customer=customer, checkout_key=key, checkout_backend=mode).first()
    if prior:
        return redirect("customer:order_detail", reference=prior.reference)
    cart = request.session.get(CART, [])
    try:
        with transaction.atomic():
            customer = DiscordCustomer.objects.select_for_update().get(pk=customer.pk)
            if not _eligible(customer):
                return _render_review(request, error="Confirme sua participação no Discord para gerar o pedido.", status=403)
            prior = CustomerOrder.objects.filter(customer=customer, checkout_key=key).first()
            if prior:
                return redirect("customer:order_detail", reference=prior.reference)
            lines = _catalog(cart, lock=True)
            total = _total(lines)
            if not cart or len(lines) != len(cart) or not 0 < total <= 9999999999 or quote["lines"] != _snapshot(lines):
                return _render_review(request, error="O carrinho ou os preços mudaram. Revise o resumo antes de confirmar.", status=409)
            delivery = {}
            if mode == "mp_live":
                link = MinecraftLink.objects.select_for_update().filter(customer=customer).first()
                if link is None:
                    return _render_review(request, error="Não foi possível confirmar seu jogador vinculado.", status=403)
                delivery = {"delivery_player_uuid": link.player_uuid, "delivery_nickname": link.player_name}
            order = CustomerOrder.objects.create(customer=customer, amount=total, checkout_key=key,
                                                 checkout_backend=mode, **delivery)
            CustomerOrderItem.objects.bulk_create([
                CustomerOrderItem(order=order, product_name=p.name, quantity=q, unit_price=p.price) for p, q in lines
            ])
    except DiscordCustomer.DoesNotExist:
        return redirect("customer:home")
    except (IntegrityError, OperationalError):
        prior = CustomerOrder.objects.filter(customer=customer, checkout_key=key, checkout_backend=mode).first()
        if prior:
            return redirect("customer:order_detail", reference=prior.reference)
        return _render_review(request, error="Não foi possível registrar o pedido. Tente novamente.", status=503)
    request.session[RECEIPT] = {"reference": str(order.reference), "cart": cart}
    request.session.pop(CART, None)
    return redirect("customer:order_detail", reference=order.reference)


def receipt(request, order):
    saved = request.session.get(RECEIPT)
    if isinstance(saved, dict) and saved.get("reference") == str(order.reference):
        request.session.pop(RECEIPT, None)
        return saved.get("cart")


def _own_order(request, reference, backend):
    customer = _get_customer(request)
    if customer is None:
        raise Http404
    return get_object_or_404(CustomerOrder, reference=reference, customer=customer, checkout_backend=backend)


@never_cache
@csrf_protect
@require_POST
def simulate(request, reference):
    mode = test_mode(request)
    if not mode:
        raise Http404
    order = _own_order(request, reference, "local_test")
    result = request.POST.get("result")
    if result not in {"approve", "decline"}:
        return HttpResponseBadRequest("Resultado de teste inválido.")
    if result == "approve":
        changed = CustomerOrder.objects.filter(pk=order.pk, payment_status=CustomerOrder.Payment.PENDING).update(
            payment_status=CustomerOrder.Payment.PAID, paid_at=timezone.now(),
        )
        if changed:
            messages.success(request, "Simulação aprovada. Nenhum pagamento ou entrega real foi realizado.")
    else:
        changed = CustomerOrder.objects.filter(pk=order.pk, payment_status=CustomerOrder.Payment.PENDING).update(
            payment_status=CustomerOrder.Payment.CANCELED,
        )
        if changed:
            messages.info(request, "Simulação recusada. Nenhum valor foi cobrado.")
    return redirect("customer:order_detail", reference=reference)


@never_cache
@csrf_protect
@require_POST
def mp_action(request, reference, action):
    mode = test_mode(request)
    if mode not in {"mp_test", mercado_pago_orders.MODE} or action not in {"preparar", "consultar"}:
        raise Http404
    order = _own_order(request, reference, mode)
    if order.payment_status != CustomerOrder.Payment.PENDING:
        return redirect("customer:order_detail", reference=reference)
    if action == "preparar" and not _eligible(order.customer):
        messages.error(request, "Confirme sua participação no Discord antes de preparar o pagamento de teste.")
    else:
        try:
            if mode == mercado_pago_orders.MODE:
                if action == "preparar":
                    mercado_pago_orders.prepare(order)
                else:
                    result = mercado_pago_orders.refresh(order)
                    if result == "confirmed":
                        messages.success(request, "Pagamento de homologação confirmado. Nenhum item foi entregue.")
                    elif result == "declined":
                        messages.info(request, "Pedido de homologação recusado, expirado ou cancelado pelo Mercado Pago.")
                    elif result in {"refunded", "charged_back"}:
                        messages.info(request, "Operação devolvida ou contestada. Nenhum item foi entregue.")
                    else:
                        messages.info(request, "O Mercado Pago ainda não confirmou o pagamento de homologação.")
            elif action == "preparar":
                mercado_pago.prepare(order)
            else:
                result = mercado_pago.refresh_result(order, payment_id=request.POST.get("payment_id", "").strip())
                if result == "confirmed":
                    messages.success(request, "Pagamento confirmado no ambiente de teste. Nenhum item foi entregue.")
                else:
                    messages.info(request, mercado_pago.RESULTS.get(result, mercado_pago.RESULTS["not_found"]))
        except mercado_pago.ProviderError:
            messages.error(request, "Não foi possível validar a operação de teste no Mercado Pago. Confira a configuração ou tente de novo.")
    return redirect("customer:order_detail", reference=reference)


@never_cache
@csrf_protect
@require_POST
def pay_live(request, reference):
    if not live_checkout.enabled(request):
        raise Http404
    order = _own_order(request, reference, "mp_live")
    if order.payment_status == CustomerOrder.Payment.PENDING:
        if not _eligible(order.customer) or not MinecraftLink.objects.filter(
                customer=order.customer, player_uuid=order.delivery_player_uuid).exists():
            messages.error(request, "Não foi possível confirmar sua conta e o jogador deste pedido. Não faça outro pagamento se já pagou.")
        else:
            try:
                return redirect(live_checkout.prepare(order, request))
            except mercado_pago_live.LivePaymentError:
                messages.error(request, "Não foi possível abrir o pagamento. Se já pagou, não pague novamente.")
    return redirect("customer:order_detail", reference=reference)

