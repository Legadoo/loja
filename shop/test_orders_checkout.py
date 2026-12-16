import json
import os
from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from customers.models import CustomerOrder, DiscordCustomer
from . import mercado_pago_orders as mp
from .models import Product
from .test_checkout import CFG, HOST

SELLER = "100000007"
OID = "ORDTST01KS5AJ6HTK2HRQ3XJ3C2JCKP9"
PAY = "PAY01J67CQQH5904WDBVZEM4JMEP3"
URL = "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=" + OID


@override_settings(DEBUG=True)
class MpOrdersCheckoutTests(TestCase):
    def setUp(self):
        self.user = DiscordCustomer.objects.create(discord_id="100000000000000311", username="qa",
            guild_id=CFG.guild_id, membership=DiscordCustomer.Membership.VERIFIED, checked_at=timezone.now())
        Product.objects.create(name="Item QA", slug="item-qa", price=Decimal("9.99"),
                               category=Product.Category.KIT, realm=Product.Realm.SURVIVAL, active=True)
        self.client = Client(HTTP_HOST=HOST)
        s = self.client.session
        s["lgz_discord_customer"] = self.user.pk
        s.save()
        self.result = "created"
        self.replacement = {}
        self.post_count = 0
        for p in (patch("shop.checkout.get_config", return_value=CFG),
                  patch.dict(os.environ, {"LGZ_MP_ORDERS_TEST_ENABLED":"1", "LGZ_MP_LIVE_ENABLED":"0",
                    "LGZ_MP_ORDERS_TEST_SELLER_ID":SELLER, "LGZ_MP_LIVE_SELLER_ID":"100000008",
                    "LGZ_MP_ORDERS_TEST_ACCESS_TOKEN":"TEST-" + "a"*25})):
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(mp, "_api", side_effect=self.gateway)
        self.api = p.start()
        self.addCleanup(p.stop)

    def gateway(self, path, payload=None, *, key=None):
        if path == "/users/me":
            return {"id": SELLER, "site_id": "MLB", "tags": ["test_user"]}
        o = CustomerOrder.objects.get()
        if path == "/v1/orders":
            self.post_count += 1
            self.assertEqual(str(key), str(o.reference))
            self.assertEqual(payload["type"], "online")
            self.assertEqual(payload["processing_mode"], "manual")
            self.assertEqual(payload["external_reference"], str(o.reference))
            self.assertEqual(payload["total_amount"], "9.99")
            self.assertEqual(payload["items"], [{"title": "Item QA", "unit_price": "9.99", "quantity": 1}])
        else:
            self.assertEqual(path, "/v1/orders/" + OID)
            self.assertIsNone(payload)
        result = {"id": OID, "type": "online", "processing_mode": "manual", "user_id": SELLER,
                  "currency": "BRL", "country_code": "BRA", "external_reference": str(o.reference),
                  "total_amount": "9.99", "status": self.result, "checkout_url": URL}
        if self.result == "processed":
            result.update(status_detail="accredited", total_paid_amount="9.99", transactions={"payments":[
                {"id": PAY, "amount":"9.99", "paid_amount":"9.99", "status":"processed", "status_detail":"accredited"}
            ]})
        return result | self.replacement

    def create(self):
        start = self.client.post(reverse("checkout_start"), {"items": json.dumps([["item-qa", 1]])})
        self.assertEqual(start.status_code, 302)
        review = self.client.get(start["Location"])
        self.assertContains(review, "homologação")
        confirm = self.client.post(reverse("checkout_confirm"), {"quote": review.context["quote"]})
        self.assertEqual(confirm.status_code, 302)
        self.order = CustomerOrder.objects.get(checkout_backend=mp.MODE)
        self.assertContains(self.client.get(confirm["Location"]), "PEDIDO DE TESTE")
        return self.order

    def action(self, action):
        response = self.client.post(reverse("checkout_mp", args=[self.order.reference, action]), follow=True)
        self.order.refresh_from_db()
        return response

    def test_browser_flow_approved_pending_and_idempotent_without_delivery(self):
        order = self.create()
        self.assertContains(self.action("preparar"), "Abrir checkout de homologação")
        self.action("preparar")
        self.assertEqual(self.post_count, 1)
        self.assertEqual(order.provider_preference, OID)
        self.assertContains(self.action("consultar"), "ainda não confirmou")
        self.result = "processed"
        self.assertContains(self.action("consultar"), "Pagamento de homologação confirmado")
        self.assertEqual(order.payment_status, CustomerOrder.Payment.PAID)
        self.assertEqual(order.delivery_status, CustomerOrder.Delivery.WAITING)
        self.assertEqual(order.provider_seller_id, "")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomerOrder.objects.filter(pk=order.pk).update(delivery_status=CustomerOrder.Delivery.PROCESSING)
        paid = order.paid_at
        self.action("consultar")
        self.assertEqual(order.paid_at, paid)

    def test_declined_order_never_delivers(self):
        order = self.create()
        self.action("preparar")
        self.result = "failed"
        self.assertContains(self.action("consultar"), "recusado")
        self.assertEqual(order.payment_status, CustomerOrder.Payment.CANCELED)
        self.assertEqual(order.delivery_status, CustomerOrder.Delivery.WAITING)

    def test_production_id_and_untrusted_link_are_not_saved_or_displayed(self):
        order = self.create()
        for replacement in ({"id": OID.replace("ORDTST", "ORD"), "checkout_url": URL.replace("ORDTST", "ORD")},
                            {"checkout_url": URL.replace("www.mercadopago.com.br", "example.test")},
                            {"user_id": "100000008"}):
            self.replacement = replacement
            response = self.action("preparar")
            self.assertNotContains(response, "Abrir checkout de homologação")
            self.assertEqual(order.provider_preference, "")

    def test_checkout_unavailable_in_production_and_other_host(self):
        self.assertEqual(Client(HTTP_HOST="localhost").get(reverse("checkout_review")).status_code, 404)
        with self.settings(DEBUG=False, SECURE_SSL_REDIRECT=False):
            self.assertEqual(self.client.get(reverse("checkout_review")).status_code, 404)
        self.api.assert_not_called()
