"""Confirmação de produção: validação de conta e pagamento; sem cobrança direta ou entrega."""
import json
import os
import re
from decimal import Decimal, InvalidOperation
from urllib.request import Request, build_opener

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from customers.models import CustomerOrder
from .mercado_pago import API, ACCOUNT_ID, PREFERENCE_ID, NoRedirect


class LivePaymentError(Exception):
    """Confirmação recusada; o pedido não foi alterado."""


@sensitive_variables("token", "test_token")
def _configuration():
    token = os.getenv("LGZ_MP_LIVE_ACCESS_TOKEN", "")
    test_token = os.getenv("LGZ_MP_TEST_ACCESS_TOKEN", "")
    live = os.getenv("LGZ_MP_LIVE_SELLER_ID", "")
    test = os.getenv("LGZ_MP_TEST_SELLER_ID", "")
    if (settings.DEBUG or os.getenv("LGZ_MP_LIVE_ENABLED") != "1"
            or os.getenv("LGZ_MP_TEST_ENABLED") == "1"
            or not ACCOUNT_ID.fullmatch(live) or not ACCOUNT_ID.fullmatch(test)
            or live == test or token == test_token
            or not re.fullmatch(r"APP_USR-[a-zA-Z0-9-]{16,300}", token)):
        raise LivePaymentError("A confirmação de produção não está habilitada com contas separadas.")
    return live, token


@sensitive_variables("token", "request", "body", "data")
def _get(path, token):
    return _request(path, token)


@sensitive_variables("token", "payload")
def _post_preference(token, payload):
    return _request("/checkout/preferences", token, payload)


@sensitive_variables("token", "payload", "request", "body", "data")
def _request(path, token, payload=None):
    request = Request(API + path, data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                 "Content-Type": "application/json"}, method="POST" if payload is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            body = response.read(524289)
        if len(body) > 524288:
            raise ValueError
        data = json.loads(body, parse_float=Decimal)
    except (OSError, ValueError, RecursionError):
        raise LivePaymentError("A consulta ao Mercado Pago falhou.") from None
    if not isinstance(data, dict):
        raise LivePaymentError("Resposta do Mercado Pago inválida.")
    return data


def _matches_seller(identity, seller):
    tags = identity.get("tags")
    return (str(identity.get("id")) == seller and identity.get("site_id") == "MLB"
            and isinstance(tags, list) and all(isinstance(t, str) for t in tags)
            and "test_user" not in tags)


def _matches_amount(payment, order):
    try:
        amount = Decimal(str(payment.get("transaction_amount")))
        refunded = Decimal(str(payment.get("transaction_amount_refunded")))
    except (InvalidOperation, ValueError):
        return False
    return (payment.get("currency_id") == "BRL" and amount.is_finite()
            and amount == order.amount and amount > 0 and refunded.is_finite() and refunded == 0
            and payment.get("refunds", []) == [])


def _payment_matches(payment, order, seller, pid):
    return (str(payment.get("id")) == pid and str(payment.get("collector_id")) == seller
            and payment.get("external_reference") == str(order.reference)
            and payment.get("live_mode") is True and payment.get("captured") is True
            and payment.get("status") == "approved" and payment.get("status_detail") == "accredited"
            and _matches_amount(payment, order))


def _merchant_matches(merchant, order, seller, pid, mid):
    collector, payments = merchant.get("collector"), merchant.get("payments")
    return (str(merchant.get("id")) == mid
            and merchant.get("preference_id") == order.provider_preference
            and merchant.get("external_reference") == str(order.reference)
            and isinstance(collector, dict) and str(collector.get("id")) == seller
            and isinstance(payments, list)
            and any(isinstance(p, dict) and str(p.get("id")) == pid for p in payments))


@sensitive_variables("token", "identity", "payment", "merchant")
def confirm_payment(reference, payment_id):
    """Confirma um pedido de produção existente. Nunca cobra, estorna nem entrega."""
    if not isinstance(payment_id, str) or not ACCOUNT_ID.fullmatch(payment_id):
        raise LivePaymentError("Identificador do pagamento inválido.")
    order = CustomerOrder.objects.filter(reference=reference, checkout_backend="mp_live").first()
    if order is None or not PREFERENCE_ID.fullmatch(order.provider_preference):
        raise LivePaymentError("Pedido de produção com preferência vinculada não encontrado.")
    if order.payment_status not in (CustomerOrder.Payment.PENDING, CustomerOrder.Payment.PAID):
        raise LivePaymentError("O pedido não aceita confirmação.")
    seller, token = _configuration()
    identity = _get("/users/me", token)
    if not _matches_seller(identity, seller):
        raise LivePaymentError("A credencial não pertence à conta vendedora real configurada.")
    payment = _get("/v1/payments/" + payment_id, token)
    if not _payment_matches(payment, order, seller, payment_id):
        raise LivePaymentError("O pagamento não satisfaz as regras de produção deste pedido.")
    merchant_ref = payment.get("order")
    merchant_id = str(merchant_ref.get("id", "")) if isinstance(merchant_ref, dict) else ""
    if not ACCOUNT_ID.fullmatch(merchant_id):
        raise LivePaymentError("O pagamento não identifica uma ordem comercial.")
    merchant = _get("/merchant_orders/" + merchant_id, token)
    if not _merchant_matches(merchant, order, seller, payment_id, merchant_id):
        raise LivePaymentError("A ordem comercial não corresponde à preferência deste pedido.")

    try:
        with transaction.atomic():
            previous = CustomerOrder.objects.filter(pk=order.pk, reference=order.reference,
                checkout_backend="mp_live", provider_preference=order.provider_preference, amount=order.amount)
            if previous.filter(payment_status=CustomerOrder.Payment.PENDING,
                provider_payment_id__isnull=True, provider_seller_id="",
                delivery_status=CustomerOrder.Delivery.WAITING).update(
                payment_status=CustomerOrder.Payment.PAID, paid_at=timezone.now(),
                provider_payment_id=payment_id, provider_seller_id=seller):
                return "confirmed"
            if previous.filter(payment_status=CustomerOrder.Payment.PAID,
                               provider_payment_id=payment_id, provider_seller_id=seller).exists():
                return "already_confirmed"
    except IntegrityError:
        raise LivePaymentError("Este pagamento já está vinculado a outro pedido.") from None
    raise LivePaymentError("O pedido mudou durante a consulta. Nenhum dado foi alterado.")
