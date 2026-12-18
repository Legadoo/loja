"""Notifications for the live Checkout Pro preferences integration."""
import hashlib
import hmac
import os
import re
from uuid import UUID

from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from customers.models import CustomerOrder
from . import mercado_pago_live as live
from .mercado_pago import ACCOUNT_ID

SECRET_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,256}")
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}")


def verified_payment_id(request, secret):
    ids = request.GET.getlist("data.id")
    if len(ids) != 1 or not ACCOUNT_ID.fullmatch(ids[0]):
        return None
    pid = ids[0]
    request_id = request.headers.get("x-request-id", "")
    signature = request.headers.get("x-signature", "")
    if not REQUEST_ID_PATTERN.fullmatch(request_id) or len(signature) > 256:
        return None
    fields = {}
    for part in signature.split(","):
        key, separator, value = part.strip().partition("=")
        if not separator or key in fields:
            return None
        fields[key] = value
    ts, mac = fields.get("ts", ""), fields.get("v1", "")
    if not re.fullmatch(r"[0-9]{1,16}", ts) or not re.fullmatch(r"[0-9a-f]{64}", mac):
        return None
    manifest = f"id:{pid};request-id:{request_id};ts:{ts};"
    expected = hmac.new(secret.encode("ascii"), manifest.encode("ascii"), hashlib.sha256).hexdigest()
    # Redeliveries are allowed: state always comes from the provider API, never this request.
    return pid if hmac.compare_digest(mac, expected) else None


@csrf_exempt
@require_POST
def payment_webhook(request):
    secret = os.getenv("LGZ_MP_LIVE_WEBHOOK_SECRET", "")
    if not request.is_secure() or not SECRET_PATTERN.fullmatch(secret):
        raise Http404
    try:
        seller, token = live._configuration()
    except live.LivePaymentError:
        raise Http404 from None
    pid = verified_payment_id(request, secret)
    if not pid:
        return HttpResponse(status=401)
    try:
        payment = live._get("/v1/payments/" + pid, token)
    except live.LivePaymentError:
        return HttpResponse(status=503)
    if (str(payment.get("id")) != pid or str(payment.get("collector_id")) != seller
            or payment.get("live_mode") is not True):
        return HttpResponse(status=200)
    try:
        reference = UUID(str(payment.get("external_reference")))
    except ValueError:
        return HttpResponse(status=200)
    order = CustomerOrder.objects.filter(reference=reference, checkout_backend="mp_live").first()
    if order is None:
        return HttpResponse(status=200)

    # An adverse update can only affect the same already-confirmed transaction.
    status = payment.get("status")
    try:
        refunded = live.Decimal(str(payment.get("transaction_amount_refunded", "0")))
        partial_refund = refunded.is_finite() and refunded > 0
    except live.InvalidOperation:
        return HttpResponse(status=503)
    if status in ("refunded", "charged_back", "in_mediation") or partial_refund:
        confirmed = CustomerOrder.objects.filter(pk=order.pk, checkout_backend="mp_live",
            provider_payment_id=pid, provider_seller_id=seller, payment_status=CustomerOrder.Payment.PAID)
        if status in ("refunded", "charged_back"):
            from django.db.models import Case, F, Value, When
            confirmed.update(payment_status=CustomerOrder.Payment.REFUNDED,
                delivery_status=Case(When(delivery_status=CustomerOrder.Delivery.DELIVERED,
                    then=F("delivery_status")), default=Value(CustomerOrder.Delivery.ISSUE)))
        else:
            confirmed.exclude(delivery_status=CustomerOrder.Delivery.DELIVERED).update(
                delivery_status=CustomerOrder.Delivery.ISSUE)
        return HttpResponse(status=200)
    if not live._payment_matches(payment, order, seller, pid):
        return HttpResponse(status=200)
    try:
        live.confirm_payment(reference, pid)
    except live.LivePaymentError:
        # The merchant order may not be visible yet; let the provider retry.
        return HttpResponse(status=503)
    return HttpResponse(status=200)
