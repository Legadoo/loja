from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from customers.models import CustomerOrder, DiscordCustomer
from . import mercado_pago_live as live

PID = "100000001"
SELLER = "100000002"
TEST_SELLER = "100000003"
MID = "100000004"
TOKEN = "APP_USR-" + "a" * 30  # Fictício; transporte simulado.
ENV = {"LGZ_MP_LIVE_ENABLED": "1", "LGZ_MP_LIVE_ACCESS_TOKEN": TOKEN,
       "LGZ_MP_TEST_ACCESS_TOKEN": "TEST-" + "b" * 30, "LGZ_MP_TEST_SELLER_ID": TEST_SELLER,
       "LGZ_MP_LIVE_SELLER_ID": SELLER, "LGZ_MP_TEST_ENABLED": "0"}


@override_settings(DEBUG=False)
class LivePaymentGuardTests(TestCase):
    def setUp(self):
        self.user = DiscordCustomer.objects.create(discord_id="100000000000000031", username="mock")
        self.order = self.make_order()
        self.env = patch.dict("os.environ", ENV)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.actor = {"id": SELLER, "site_id": "MLB", "tags": []}
        self.payment = {
            "id": PID, "collector_id": SELLER, "external_reference": str(self.order.reference),
            "live_mode": True, "captured": True, "status": "approved",
            "status_detail": "accredited", "currency_id": "BRL", "transaction_amount": "9.99",
            "transaction_amount_refunded": 0, "refunds": [], "order": {"id": MID},
        }
        self.merchant = {"id": MID, "external_reference": str(self.order.reference),
                         "collector": {"id": SELLER}, "preference_id": self.order.provider_preference,
                         "payments": [{"id": PID}]}
        self.http = patch.object(live, "_get", side_effect=self.get)
        self.get_mock = self.http.start()
        self.addCleanup(self.http.stop)

    def make_order(self, mode="mp_live"):
        return CustomerOrder.objects.create(customer=self.user, checkout_backend=mode,
            provider_preference="test-fixture-pref", amount=Decimal("9.99"))

    def get(self, path, token):
        self.assertEqual(token, TOKEN)
        return {"/users/me": self.actor, "/v1/payments/" + PID: self.payment,
                "/merchant_orders/" + MID: self.merchant}[path]

    def test_confirms_once_without_delivering(self):
        self.assertEqual(live.confirm_payment(self.order.reference, PID), "confirmed")
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PAID)
        self.assertEqual(self.order.provider_seller_id, SELLER)
        self.assertEqual(self.order.provider_payment_id, PID)
        self.assertEqual(self.order.delivery_status, CustomerOrder.Delivery.WAITING)
        self.assertEqual(live.confirm_payment(self.order.reference, PID), "already_confirmed")

    def test_rejects_test_seller_even_if_payment_looks_live(self):
        self.actor["tags"] = ["test_user"]
        with self.assertRaises(live.LivePaymentError):
            live.confirm_payment(self.order.reference, PID)
        self.get_mock.assert_called_once_with("/users/me", TOKEN)
        self.actor = {"id": SELLER, "site_id": "MLB", "tags": []}
        self.payment["collector_id"] = TEST_SELLER
        with self.assertRaises(live.LivePaymentError):
            live.confirm_payment(self.order.reference, PID)

    def test_simulation_and_test_orders_are_not_even_queried(self):
        for mode in ("mp_test", "local_test", ""):
            order = self.make_order(mode)
            with self.assertRaises(live.LivePaymentError):
                live.confirm_payment(order.reference, PID)
        self.get_mock.assert_not_called()

    def test_fails_closed_for_invalid_environment(self):
        for scope in ({"LGZ_MP_LIVE_ENABLED": "0"}, {"LGZ_MP_TEST_ENABLED": "1"},
                      {"LGZ_MP_TEST_SELLER_ID": SELLER}, {"LGZ_MP_TEST_ACCESS_TOKEN": TOKEN},
                      {"LGZ_MP_LIVE_ACCESS_TOKEN": ENV["LGZ_MP_TEST_ACCESS_TOKEN"]}):
            with patch.dict("os.environ", scope), self.assertRaises(live.LivePaymentError):
                live.confirm_payment(self.order.reference, PID)
        with self.settings(DEBUG=True), self.assertRaises(live.LivePaymentError):
            live.confirm_payment(self.order.reference, PID)
        self.get_mock.assert_not_called()

    def test_rejects_wrong_reference_money_or_status(self):
        for field, bad in (("id", "9"), ("external_reference", "other"),
                           ("currency_id", "USD"), ("transaction_amount", "9.98"),
                           ("transaction_amount_refunded", 1), ("live_mode", False),
                           ("captured", False), ("status", "charged_back"), ("status_detail", "pending")):
            with self.subTest(field=field), patch.dict(self.payment, {field: bad}), self.assertRaises(live.LivePaymentError):
                live.confirm_payment(self.order.reference, PID)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PENDING)

    def test_rejects_wrong_preference_and_duplicate_payment(self):
        with patch.dict(self.merchant, {"preference_id": "other-pref"}), self.assertRaises(live.LivePaymentError):
            live.confirm_payment(self.order.reference, PID)
        other = self.make_order()
        CustomerOrder.objects.filter(pk=other.pk).update(provider_payment_id=PID)
        with self.assertRaisesMessage(live.LivePaymentError, "outro pedido"):
            live.confirm_payment(self.order.reference, PID)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PENDING)

    def test_database_blocks_delivery_without_real_confirmation(self):
        for mode in ("mp_test", "local_test", "", "mp_live"):
            for state in (CustomerOrder.Delivery.PROCESSING, CustomerOrder.Delivery.DELIVERED):
                order = self.make_order(mode)
                with self.subTest(mode=mode, state=state), self.assertRaises(IntegrityError), transaction.atomic():
                    evidence = {"provider_seller_id": SELLER, "provider_payment_id": PID, "paid_at": timezone.now()} if mode != "mp_live" else {}
                    CustomerOrder.objects.filter(pk=order.pk).update(
                        payment_status=CustomerOrder.Payment.PAID, delivery_status=state, **evidence)
