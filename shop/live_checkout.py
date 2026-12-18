"""Create Checkout Pro preferences for new, live-only orders."""
from datetime import timedelta
import os

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from customers.models import CustomerOrder
from customers.minecraft_link import minecraft_login_required
from . import mercado_pago_live as live
from .mercado_pago import checkout_link
from .live_webhook import SECRET_PATTERN


def enabled(request):
    if (not minecraft_login_required() or not getattr(settings, "LGZ_PUBLIC_CHECKOUT", False) or not request.is_secure()
            or settings.DEBUG or request.get_host() != os.getenv("DJANGO_PUBLIC_HOST")
            or not SECRET_PATTERN.fullmatch(os.getenv("LGZ_MP_LIVE_WEBHOOK_SECRET", ""))):
        return False
    try:
        live._configuration()
    except live.LivePaymentError:
        return False
    return True


@sensitive_variables("token", "payload")
def prepare(order, request):
    if (not enabled(request) or order.checkout_backend != "mp_live"
            or order.payment_status != CustomerOrder.Payment.PENDING):
        raise live.LivePaymentError("Checkout indisponível.")
    if order.provider_preference:
        url = checkout_link(order.provider_url, order.provider_preference)
        if not url:
            raise live.LivePaymentError("Link de pagamento inválido.")
        return url
    now = timezone.now()
    unclaimed = CustomerOrder.objects.filter(pk=order.pk, checkout_backend="mp_live",
        payment_status=CustomerOrder.Payment.PENDING, provider_preference="")
    if unclaimed.filter(provider_claimed_at__isnull=True).update(provider_claimed_at=now) != 1:
        raise live.LivePaymentError("Já há uma preparação em andamento.")
    claimed = unclaimed.filter(provider_claimed_at=now)
    try:
        seller, token = live._configuration()
        if not live._matches_seller(live._get("/users/me", token), seller):
            raise live.LivePaymentError("Credencial da conta vendedora inválida.")
        items = list(order.items.all())
        if not items or any(i.unit_price < 0 or i.quantity < 1 for i in items) or sum(
                i.unit_price * i.quantity for i in items) != order.amount:
            raise live.LivePaymentError("Itens do pedido inconsistentes.")
        origin = "https://" + request.get_host()
        receipt = origin + reverse("customer:order_detail", args=[order.reference])
        payload = {
            "external_reference": str(order.reference),
            "items": [{"title": i.product_name, "quantity": i.quantity,
                       "unit_price": float(i.unit_price), "currency_id": "BRL"} for i in items],
            "back_urls": dict.fromkeys(("success", "pending", "failure"), receipt),
            "notification_url": origin + reverse("mp_live_webhook") + "?source_news=webhooks",
            "expires": True,
            "expiration_date_from": now.isoformat(timespec="milliseconds"),
            "expiration_date_to": (now + timedelta(hours=1)).isoformat(timespec="milliseconds"),
        }
        result = live._post_preference(token, payload)
        pref = result.get("id")
        url = checkout_link(result.get("init_point"), pref) if isinstance(pref, str) else ""
        if (not url or str(result.get("collector_id")) != seller
                or result.get("external_reference") != str(order.reference)):
            raise live.LivePaymentError("Preferência de pagamento inconsistente.")
        if claimed.update(provider_preference=pref, provider_url=url, provider_claimed_at=None) != 1:
            raise live.LivePaymentError("Pedido foi alterado durante a preparação.")
        return url
    finally:
        claimed.update(provider_claimed_at=None)

