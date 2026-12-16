"""Checkout Pro Orders exclusivo de homologação, sem operação de produção."""
import json
import os
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from customers.models import CustomerOrder
from .mercado_pago import API, ACCOUNT_ID, NoRedirect, ProviderError

MODE = "mp_orders"
ORDER_ID = re.compile(r"ORDTST[0-9A-Z]{26}")
PAY_ID = re.compile(r"PAY[0-9A-Z]{26}")
TOKEN = re.compile(r"(?:TEST|APP_USR)-[a-zA-Z0-9-]{16,300}")


def requested():
    return os.getenv("LGZ_MP_ORDERS_TEST_ENABLED") == "1"


def configured():
    return bool(settings.DEBUG and requested()
                and os.getenv("LGZ_MP_LIVE_ENABLED") != "1"
                and ACCOUNT_ID.fullmatch(os.getenv("LGZ_MP_ORDERS_TEST_SELLER_ID", ""))
                and TOKEN.fullmatch(os.getenv("LGZ_MP_ORDERS_TEST_ACCESS_TOKEN", "")))


@sensitive_variables("token", "req", "body", "obj", "payload", "headers")
def _api(path, payload=None, *, key=None):
    if not configured():
        raise ProviderError
    token = os.environ["LGZ_MP_ORDERS_TEST_ACCESS_TOKEN"]
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    if payload is not None:
        headers.update({"Content-Type": "application/json", "X-Idempotency-Key": str(key)})
    req = Request(API + path, data=None if payload is None else json.dumps(payload).encode("utf-8"),
                  headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            body = response.read(524289)
        if len(body) > 524288:
            raise ValueError
        obj = json.loads(body, parse_float=Decimal)
    except (OSError, ValueError, RecursionError):
        raise ProviderError from None
    if not isinstance(obj, dict):
        raise ProviderError
    return obj


@sensitive_variables("identity")
def _verified_seller():
    seller = os.environ.get("LGZ_MP_ORDERS_TEST_SELLER_ID", "")
    identity = _api("/users/me")
    tags = identity.get("tags")
    if (str(identity.get("id")) != seller or identity.get("site_id") != "MLB"
            or not isinstance(tags, list) or "test_user" not in tags
            or seller == os.getenv("LGZ_MP_LIVE_SELLER_ID")):
        raise ProviderError
    return seller


def checkout_link(url, order_id):
    if not isinstance(url, str) or not 0 < len(url) <= 600 or not url.isascii() or not ORDER_ID.fullmatch(order_id):
        return ""
    if any(ord(c) < 33 for c in url) or "\\" in url:
        return ""
    try:
        p = urlsplit(url)
        if (p.scheme == "https" and p.netloc in {"www.mercadopago.com.br", "mercadopago.com.br"}
                and p.path == "/checkout/v1/redirect" and not p.fragment and p.query == "order_id=" + order_id):
            return url
    except ValueError:
        pass
    return ""


def _amount(value, total):
    try:
        n = Decimal(str(value))
        return n.is_finite() and n == total and n > 0
    except (InvalidOperation, ValueError):
        return False


def _matches(result, order, seller):
    return (result.get("type") == "online" and result.get("processing_mode") == "manual"
            and str(result.get("user_id")) == seller and result.get("currency") == "BRL"
            and result.get("country_code") == "BRA"
            and result.get("external_reference") == str(order.reference)
            and _amount(result.get("total_amount"), order.amount))


def _ready(order):
    if not configured() or order.checkout_backend != MODE or order.payment_status != CustomerOrder.Payment.PENDING:
        raise ProviderError


@sensitive_variables("result")
def prepare(order):
    _ready(order)
    if order.provider_preference:
        return
    seller = _verified_seller()
    items = [{"title": i.product_name, "quantity": i.quantity, "unit_price": str(i.unit_price)}
             for i in order.items.all()]
    if not items:
        raise ProviderError
    result = _api("/v1/orders", {
        "type": "online", "processing_mode": "manual", "total_amount": str(order.amount),
        "external_reference": str(order.reference), "items": items,
    }, key=order.reference)
    provider_id = str(result.get("id", ""))
    url = checkout_link(result.get("checkout_url"), provider_id)
    if not url or not _matches(result, order, seller) or result.get("status") != "created":
        raise ProviderError
    try:
        qs = CustomerOrder.objects.filter(pk=order.pk, checkout_backend=MODE,
                                          payment_status=CustomerOrder.Payment.PENDING)
        if not (qs.filter(provider_preference="").update(provider_preference=provider_id, provider_url=url)
                or qs.filter(provider_preference=provider_id).exists()):
            raise ProviderError
    except IntegrityError:
        raise ProviderError from None


@sensitive_variables("result", "payments", "transactions")
def refresh(order):
    _ready(order)
    provider_id = order.provider_preference
    if not ORDER_ID.fullmatch(provider_id):
        raise ProviderError
    seller = _verified_seller()
    result = _api("/v1/orders/" + provider_id)
    if result.get("id") != provider_id or not _matches(result, order, seller):
        raise ProviderError
    status = result.get("status")
    qs = CustomerOrder.objects.filter(pk=order.pk, amount=order.amount, provider_preference=provider_id,
                                      checkout_backend=MODE, payment_status=CustomerOrder.Payment.PENDING)
    if status in {"failed", "canceled", "expired"}:
        qs.update(payment_status=CustomerOrder.Payment.CANCELED)
        return "declined"
    if status == "refunded":
        return "refunded"
    if status == "charged_back":
        return "charged_back"
    if status != "processed":
        return "pending"
    transactions = result.get("transactions")
    payments = transactions.get("payments") if isinstance(transactions, dict) else None
    if (result.get("status_detail") != "accredited" or not _amount(result.get("total_paid_amount"), order.amount)
            or not isinstance(payments, list) or len(payments) != 1 or not isinstance(payments[0], dict)
            or transactions.get("refunds", []) != [] or transactions.get("chargebacks", []) != []):
        raise ProviderError
    payment = payments[0]
    if (not PAY_ID.fullmatch(str(payment.get("id", ""))) or payment.get("status") != "processed"
            or payment.get("status_detail") != "accredited" or not _amount(payment.get("amount"), order.amount)
            or not _amount(payment.get("paid_amount"), order.amount)):
        raise ProviderError
    # ORDTST é único no banco. Nenhuma evidência de produção ou alteração de entrega é gravada.
    if qs.update(payment_status=CustomerOrder.Payment.PAID, paid_at=timezone.now()):
        return "confirmed"
    if CustomerOrder.objects.filter(pk=order.pk, provider_preference=provider_id,
                                    checkout_backend=MODE, payment_status=CustomerOrder.Payment.PAID).exists():
        return "confirmed"
    raise ProviderError
