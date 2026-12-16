import json
import os
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from customers.models import CustomerOrder, DiscordCustomer
from customers.discord_config import DiscordConfig
from . import checkout, mercado_pago
from .models import Product

HOST = "127.0.0.1:8077"
CFG = DiscordConfig("100000000000000001", "", "100000000000000002",
                    "http://127.0.0.1:8077/conta/discord/retorno/", "", True)


@override_settings(DEBUG=True)
class CheckoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = DiscordCustomer.objects.create(discord_id="100000000000000003", username="cliente-de-teste",
            guild_id=CFG.guild_id, membership=DiscordCustomer.Membership.VERIFIED, checked_at=timezone.now())
        cls.other = DiscordCustomer.objects.create(discord_id="100000000000000004", username="outro-teste",
            guild_id=CFG.guild_id, membership=DiscordCustomer.Membership.VERIFIED, checked_at=timezone.now())
        cls.product = Product.objects.create(name="Kit QA", slug="kit-qa", price=Decimal("19.90"),
            category=Product.Category.KIT, realm=Product.Realm.SURVIVAL, active=True)

    def setUp(self):
        self.client = Client(HTTP_HOST=HOST)
        for p in (patch("shop.checkout.get_config", return_value=CFG), patch.dict(os.environ, {"LGZ_MP_TEST_ENABLED": "0", "LGZ_STORE_LOCAL_SIMULATOR": "1"})):
            p.start()
            self.addCleanup(p.stop)

    def login(self, who=None):
        session = self.client.session
        session["lgz_discord_customer"] = (who or self.user).pk
        session.save()

    def review(self, cart=None):
        start = self.client.post(reverse("checkout_start"), {"items": json.dumps(cart or [["kit-qa", 2]])})
        self.assertEqual(start.status_code, 302)
        return self.client.get(start["Location"])

    def create_order(self):
        self.login()
        quote = self.review().context["quote"]
        response = self.client.post(reverse("checkout_confirm"), {"quote": quote})
        self.assertEqual(response.status_code, 302)
        return CustomerOrder.objects.get(), response, quote

    def test_checkout_creates_snapshot_and_is_idempotent(self):
        order, response, quote = self.create_order()
        self.assertEqual(order.amount, Decimal("39.80"))
        self.assertEqual(order.customer, self.user)
        self.assertEqual(order.checkout_backend, "local_test")
        self.assertEqual(order.items.get().product_name, "Kit QA")
        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(order.payment_status, CustomerOrder.Payment.PENDING)
        again = self.client.post(reverse("checkout_confirm"), {"quote": quote})
        self.assertEqual(response["Location"], again["Location"])
        self.assertEqual(CustomerOrder.objects.count(), 1)
        self.assertContains(self.client.get(response["Location"]), "PEDIDO DE TESTE")
        self.assertContains(self.client.get(reverse("customer:orders")), "Pedido de teste")

    def test_price_change_requires_another_review(self):
        self.login()
        quote = self.review().context["quote"]
        Product.objects.filter(pk=self.product.pk).update(price=Decimal("26.90"))
        result = self.client.post(reverse("checkout_confirm"), {"quote": quote})
        self.assertContains(result, "R$ 53,80", status_code=409)
        self.assertFalse(CustomerOrder.objects.exists())

    def test_unpublished_or_unavailable_cannot_be_ordered(self):
        self.login()
        quote = self.review().context["quote"]
        Product.objects.filter(pk=self.product.pk).update(active=False)
        self.assertContains(self.client.post(reverse("checkout_confirm"), {"quote": quote}), "itens indisponíveis", status_code=409)
        self.assertFalse(CustomerOrder.objects.exists())

    def test_no_membership_or_old_membership(self):
        self.assertContains(self.review(), "Entre com o Discord")
        self.login()
        quote = self.review().context["quote"]
        DiscordCustomer.objects.filter(pk=self.user.pk).update(checked_at=timezone.now()-timedelta(hours=1))
        denied = self.client.post(reverse("checkout_confirm"), {"quote": quote})
        self.assertContains(denied, "Confirme sua participação", status_code=403)
        self.assertFalse(CustomerOrder.objects.exists())

    def test_approve_local_without_delivery(self):
        order, _, _ = self.create_order()
        route = reverse("checkout_simulate", args=[order.reference])
        self.assertEqual(self.client.get(route).status_code, 405)
        self.assertEqual(self.client.post(route, {"result":"approve"}).status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, CustomerOrder.Payment.PAID)
        self.assertEqual(order.delivery_status, CustomerOrder.Delivery.WAITING)
        self.assertIsNone(order.delivery_player_uuid)
        first_paid = order.paid_at
        self.client.post(route, {"result":"decline"})
        order.refresh_from_db()
        self.assertEqual(order.paid_at, first_paid)
        self.assertEqual(order.payment_status, CustomerOrder.Payment.PAID)

    def test_denied_cross_account_and_mp_order_cannot_be_simulated(self):
        order, _, _ = self.create_order()
        route = reverse("checkout_simulate", args=[order.reference])
        self.login(self.other)
        self.assertEqual(self.client.post(route, {"result":"approve"}).status_code, 404)
        self.login()
        CustomerOrder.objects.filter(pk=order.pk).update(checkout_backend="mp_test")
        self.assertEqual(self.client.post(route, {"result":"approve"}).status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, CustomerOrder.Payment.PENDING)

    def test_invalid_cart_quote_and_csrf(self):
        self.login()
        url = reverse("checkout_start")
        for malformed in ([["slug", True]], [["slug", 100]], [["slug", 1], ["slug", 2]], [["/bad", 1]], {"items":[]}, [["kit-qa", 1, "1.00"]]):
            self.assertEqual(self.client.post(url, {"items":json.dumps(malformed)}).status_code, 400)
        quote = self.review().context["quote"]
        self.assertEqual(self.client.post(reverse("checkout_confirm"), {"quote":quote+"x"}).status_code, 409)
        csrf = Client(enforce_csrf_checks=True, HTTP_HOST=HOST)
        self.assertEqual(csrf.post(url, {"items":json.dumps([["kit-qa", 1]])}).status_code, 403)
        self.assertFalse(CustomerOrder.objects.exists())

    def test_checkout_disabled_elsewhere_even_with_debug(self):
        self.assertEqual(Client(HTTP_HOST="localhost").get(reverse("checkout_review")).status_code, 404)
        with self.settings(DEBUG=False, SECURE_SSL_REDIRECT=False):
            self.assertEqual(self.client.get(reverse("checkout_review")).status_code, 404)
            self.assertNotContains(self.client.get(reverse("home")), "Revisar pedido de teste")


@override_settings(DEBUG=True)
class GatewayTests(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"LGZ_MP_TEST_ENABLED":"1", "LGZ_MP_TEST_SELLER_ID":"12345",
                                     "LGZ_MP_TEST_ACCESS_TOKEN":"APP_USR-DUMMY-NOT-A-CREDENTIAL"})
        env.start()
        self.addCleanup(env.stop)
        user = DiscordCustomer.objects.create(discord_id="100000000000000008", username="qa")
        self.order = CustomerOrder.objects.create(customer=user, amount=Decimal("19.90"), checkout_backend="mp_test")
        self.order.items.create(product_name="Kit QA", quantity=1, unit_price=Decimal("19.90"))
        self.identity = {"id":12345, "site_id":"MLB", "tags":["test_user"]}
        self.pref = {"collector_id":12345, "id":"12345-test-ref", "external_reference":str(self.order.reference),
                     "init_point":"https://www.mercadopago.com.br/checkout/v1/redirect?pref_id=12345-test-ref"}
        self.payment = {"id":76543, "collector_id":12345, "external_reference":str(self.order.reference), "live_mode":False,
                        "status":"approved", "status_detail":"accredited", "currency_id":"BRL", "transaction_amount":Decimal("19.90")}

    def test_refuses_unverified_seller_without_creating_preference(self):
        with patch("shop.mercado_pago._api", return_value=dict(self.identity, tags=[])) as api:
            with self.assertRaises(mercado_pago.ProviderError):
                mercado_pago.prepare(self.order)
            api.assert_called_once_with("/users/me")
        self.order.refresh_from_db()
        self.assertFalse(self.order.provider_preference)
        self.assertIsNone(self.order.provider_claimed_at)

    def test_preference_uses_order_snapshot_origin_and_verified_seller(self):
        with patch("shop.mercado_pago._api", side_effect=[self.identity,self.pref]) as api:
            mercado_pago.prepare(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.provider_preference,self.pref["id"])
        self.assertEqual(self.order.provider_url,self.pref["init_point"])
        self.assertEqual(api.call_args.args[1]["items"][0]["unit_price"],19.9)
        self.assertEqual(api.call_args.args[1]["external_reference"],str(self.order.reference))
        with patch("shop.mercado_pago._api") as api:
            mercado_pago.prepare(self.order)
            api.assert_not_called()

    def test_payment_requires_server_lookup_and_all_matching_fields(self):
        self.order.provider_preference = self.pref["id"]
        self.order.save(update_fields=["provider_preference"])
        search = {"results":[{"id":76543, "external_reference":str(self.order.reference)}]}
        altered = [{"live_mode":True}, {"live_mode":None}, {"currency_id":"USD"}, {"transaction_amount":"0.01"},
                   {"collector_id":99}, {"status":"pending"}, {"status_detail":"pending_review_manual"},
                   {"external_reference":"wrong"}, {"transaction_amount_refunded":19.9}]
        for fields in altered:
            with self.subTest(fields=fields), patch("shop.mercado_pago._api", side_effect=[self.identity,search,self.payment|fields,{"elements":[]}]):
                self.assertFalse(mercado_pago.refresh(self.order))
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PENDING)
        with patch("shop.mercado_pago._api", side_effect=[self.identity,search,self.payment]) as api:
            self.assertTrue(mercado_pago.refresh(self.order))
            self.assertTrue(api.call_args_list[1].args[0].startswith("/v1/payments/search?"))
            api.assert_called_with("/v1/payments/76543")
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PAID)
        self.assertEqual(self.order.provider_payment_id, "76543")
        self.assertEqual(self.order.delivery_status, CustomerOrder.Delivery.WAITING)

    def test_rejects_checkout_urls_outside_expected_origin_or_preference(self):
        for url in ("https://www.mercadopago.com.br.example.test/checkout/v1/redirect?pref_id=12345-test-ref",
                    "https://www.mercadopago.com.br/checkout/v1/redirect?pref_id=wrong",
                    "http://www.mercadopago.com.br/checkout/v1/redirect?pref_id=12345-test-ref"):
            self.assertEqual(mercado_pago.checkout_link(url, self.pref["id"]), "")

    def test_preference_fallback_confirms_same_order_only(self):
        self.order.provider_preference = self.pref["id"]
        self.order.save(update_fields=["provider_preference"])
        merchant = {"preference_id":self.pref["id"],"external_reference":str(self.order.reference),
                    "collector":{"id":12345},"payments":[{"id":76543}]}
        with patch("shop.mercado_pago._api", side_effect=[self.identity,{"results":[]},
                    {"elements":[merchant]}, self.payment|{"external_reference":None}]) as api:
            self.assertTrue(mercado_pago.refresh(self.order))
            self.assertIn("preference_id=",api.call_args_list[2].args[0])
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status,CustomerOrder.Payment.PAID)
        self.assertEqual(self.order.delivery_status,CustomerOrder.Delivery.WAITING)

    def test_direct_id_keeps_matching_and_sandbox_checks(self):
        self.order.provider_preference = self.pref["id"]
        self.order.save(update_fields=["provider_preference"])
        with patch("shop.mercado_pago._api", side_effect=[self.identity,self.payment|{"live_mode":True}]):
            self.assertEqual(mercado_pago.refresh_result(self.order, "76543"), "not_test")
        with patch("shop.mercado_pago._api", side_effect=[self.identity,self.payment|{"external_reference":"another"}]):
            self.assertEqual(mercado_pago.refresh_result(self.order, "76543"), "reference")
        with patch("shop.mercado_pago._api", side_effect=[self.identity,self.payment]) as api:
            self.assertTrue(mercado_pago.refresh(self.order, "76543"))
            api.assert_called_with("/v1/payments/76543")
