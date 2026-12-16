"""Experimental Checkout Pro adapter, enabled only for the local test shop."""
import json
import os
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, HTTPRedirectHandler, build_opener

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from customers.models import CustomerOrder

API = "https://api.mercadopago.com"
ACCOUNT_ID = re.compile(r"[1-9][0-9]{0,19}")
PREFERENCE_ID = re.compile(r"[a-zA-Z0-9-]{6,100}")


class ProviderError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configured():
    return bool(settings.DEBUG and os.getenv("LGZ_MP_TEST_ENABLED") == "1"
                and ACCOUNT_ID.fullmatch(os.getenv("LGZ_MP_TEST_SELLER_ID", ""))
                and re.fullmatch(r"(?:TEST|APP_USR)-[a-zA-Z0-9-]{16,300}", os.getenv("LGZ_MP_TEST_ACCESS_TOKEN", "")))


@sensitive_variables("token", "request", "payload", "body")
def _api(path, payload=None):
    if not configured():
        raise ProviderError
    token = os.environ["LGZ_MP_TEST_ACCESS_TOKEN"]
    request = Request(API + path, data=None if payload is None else json.dumps(payload).encode("utf-8"), headers={
        "Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json",
    })
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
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
    # O prefixo APP_USR por si só também aparece fora da sandbox.
    seller = os.environ.get("LGZ_MP_TEST_SELLER_ID", "")
    if not configured():
        raise ProviderError
    identity = _api("/users/me")
    tags = identity.get("tags")
    if (str(identity.get("id")) != seller or identity.get("site_id") != "MLB"
            or not isinstance(tags, list) or "test_user" not in tags):
        raise ProviderError
    return seller


def checkout_link(url, pref_id):
    if not isinstance(url, str) or not 0 < len(url) <= 600 or not url.isascii() or any(ord(c) < 33 for c in url) or "\\" in url:
        return ""
    try:
        parsed = urlsplit(url)
        params = parse_qs(parsed.query, max_num_fields=15)
    except ValueError:
        return ""
    if (parsed.scheme == "https" and parsed.netloc in {"www.mercadopago.com.br", "mercadopago.com.br"}
            and parsed.path == "/checkout/v1/redirect" and not parsed.fragment
            and params.get("pref_id") == [pref_id] and PREFERENCE_ID.fullmatch(pref_id)):
        return url
    return ""


def _backend_ready(order):
    if not configured() or order.checkout_backend != "mp_test" or order.payment_status != CustomerOrder.Payment.PENDING:
        raise ProviderError


def prepare(order):
    _backend_ready(order)
    if order.provider_preference:
        return
    now = timezone.now()
    # Claim the preference creation without holding a DB write lock during network I/O.
    claimed = CustomerOrder.objects.filter(pk=order.pk, provider_preference="", provider_claimed_at__isnull=True,
        payment_status=CustomerOrder.Payment.PENDING).update(provider_claimed_at=now)
    if not claimed:
        raise ProviderError
    orders = CustomerOrder.objects.filter(pk=order.pk, provider_claimed_at=now, provider_preference="")
    try:
        seller = _verified_seller()
        payload = {
            "external_reference": str(order.reference),
            "items": [{"title": i.product_name, "quantity": i.quantity, "unit_price": float(i.unit_price),
                       "currency_id": "BRL"} for i in order.items.all()],
            "expires": True,
            "expiration_date_from": now.isoformat(timespec="milliseconds"),
            "expiration_date_to": (now + timedelta(hours=1)).isoformat(timespec="milliseconds"),
        }
        if not payload["items"]:
            raise ProviderError
        result = _api("/checkout/preferences", payload)
        pref = result.get("id")
        url = checkout_link(result.get("init_point"), pref) if isinstance(pref, str) else ""
        if not url or str(result.get("collector_id")) != seller or result.get("external_reference") != str(order.reference):
            raise ProviderError
        if orders.update(provider_preference=pref, provider_url=url, provider_claimed_at=None) != 1:
            raise ProviderError
    except ProviderError:
        orders.update(provider_claimed_at=None)
        raise


RESULTS = {
    "not_found": "Ainda não há pagamento associado a esta preferência no Mercado Pago.",
    "pending": "O Mercado Pago encontrou a operação, mas o pagamento ainda não foi aprovado e creditado.",
    "not_test": "A API não classificou a operação como teste. A loja não alterou o status.",
    "refund": "A operação tem algum valor estornado. O pedido não foi marcado como pago.",
    "amount": "O valor ou a moeda da operação diferem do pedido.",
    "reference": "O pagamento não está associado a esse pedido.",
    "seller_or_id": "O pagamento não corresponde à conta vendedora de teste ou ao ID informado.",
    "lookup_failed": "Não foi possível consultar o pagamento informado com as credenciais de teste.",
    "invalid_id": "Informe apenas os números do ID do pagamento, não o ID do pedido.",
    "no_preference": "Este pedido ainda não tem uma preferência do Mercado Pago.",
}


def _payment_mismatch(payment, order, seller, payment_id, *, linked_by_preference=False):
    if str(payment.get("id")) != payment_id or str(payment.get("collector_id")) != seller:
        return "seller_or_id"
    reference = payment.get("external_reference")
    if reference != str(order.reference) and not (reference in (None, "") and linked_by_preference):
        return "reference"
    if payment.get("live_mode") is not False:
        return "not_test"
    try:
        amount = Decimal(str(payment.get("transaction_amount")))
        refunded = Decimal(str(payment.get("transaction_amount_refunded") or 0))
    except (InvalidOperation, ValueError):
        return "amount"
    if payment.get("currency_id") != "BRL" or not amount.is_finite() or amount != order.amount:
        return "amount"
    if not refunded.is_finite() or refunded != 0:
        return "refund"
    if payment.get("status") != "approved" or payment.get("status_detail") != "accredited":
        return "pending"
    return ""


def _search_ids(order):
    result = _api("/v1/payments/search?" + urlencode({
        "external_reference": str(order.reference), "sort": "date_created", "criteria": "desc", "limit": 10,
    })).get("results")
    if not isinstance(result, list):
        raise ProviderError
    for hit in result[:10]:
        if isinstance(hit, dict) and hit.get("external_reference") == str(order.reference):
            pid = str(hit.get("id", ""))
            if ACCOUNT_ID.fullmatch(pid):
                yield pid


def _merchant_ids(order, seller):
    if not PREFERENCE_ID.fullmatch(order.provider_preference):
        raise ProviderError
    result = _api("/merchant_orders/search?" + urlencode({
        "preference_id": order.provider_preference, "limit": 10,
    })).get("elements")
    if not isinstance(result, list):
        raise ProviderError
    for row in result[:10]:
        if not isinstance(row, dict) or row.get("preference_id") != order.provider_preference:
            continue
        if row.get("external_reference") not in (None, "", str(order.reference)):
            continue
        merchant_seller = row.get("collector")
        if isinstance(merchant_seller, dict) and merchant_seller.get("id") is not None and str(merchant_seller["id"]) != seller:
            continue
        payments = row.get("payments")
        if not isinstance(payments, list):
            continue
        for hit in payments[:10]:
            if isinstance(hit, dict):
                pid = str(hit.get("id", ""))
                if ACCOUNT_ID.fullmatch(pid):
                    yield pid


def _confirm(order, payment_id):
    try:
        changed = CustomerOrder.objects.filter(pk=order.pk, checkout_backend="mp_test", provider_payment_id__isnull=True,
            payment_status=CustomerOrder.Payment.PENDING).update(
                provider_payment_id=payment_id, payment_status=CustomerOrder.Payment.PAID, paid_at=timezone.now(),
            )
    except IntegrityError as exc:
        raise ProviderError from exc
    return bool(changed or CustomerOrder.objects.filter(pk=order.pk, provider_payment_id=payment_id).exists())


@sensitive_variables("checked", "payment")
def refresh_result(order, payment_id=""):
    _backend_ready(order)
    if not order.provider_preference:
        return "no_preference"
    if payment_id and not ACCOUNT_ID.fullmatch(payment_id):
        return "invalid_id"
    seller = _verified_seller()
    # Searches are discovery only. The single-payment API remains authoritative.
    checked = {}
    reasons = set()
    errors = 0

    def check(pid, linked=False):
        if pid not in checked:
            if len(checked) >= 6:
                return False
            try:
                checked[pid] = _api("/v1/payments/" + pid)
            except ProviderError:
                checked[pid] = None
                reasons.add("lookup_failed")
        payment = checked[pid]
        if payment is None:
            return False
        reason = _payment_mismatch(payment, order, seller, pid, linked_by_preference=linked)
        if reason:
            reasons.add(reason)
            return False
        return _confirm(order, pid)

    if payment_id:
        if check(payment_id):
            return "confirmed"
        if reasons != {"reference"} or checked[payment_id].get("external_reference") not in (None, ""):
            return next(iter(reasons), "not_found")
    else:
        try:
            for pid in dict.fromkeys(_search_ids(order)):
                if check(pid):
                    return "confirmed"
        except ProviderError:
            errors += 1

    try:
        for pid in dict.fromkeys(_merchant_ids(order, seller)):
            if (not payment_id or pid == payment_id) and check(pid, linked=True):
                return "confirmed"
    except ProviderError:
        errors += 1
    if errors == (1 if payment_id else 2) and not reasons:
        raise ProviderError
    return next((code for code in ("not_test", "refund", "amount", "pending", "reference", "seller_or_id", "lookup_failed") if code in reasons), "not_found")


def refresh(order, payment_id=""):
    return refresh_result(order, payment_id) == "confirmed"
