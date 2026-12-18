import hashlib
import hmac
from unittest.mock import patch

from django.test import Client, override_settings
from django.urls import reverse

from customers.models import CustomerOrder, CustomerOrderItem
from .test_live_payment import LivePaymentGuardTests, PID, SELLER
from . import mercado_pago_live as live

HOST = "loja.example.com"
SECRET = "a" * 64


@override_settings(DEBUG=False, ALLOWED_HOSTS=[HOST], LGZ_PUBLIC_CHECKOUT=True, LGZ_MINECRAFT_LOGIN_REQUIRED=True)
class LiveCheckoutFlowTests(LivePaymentGuardTests):
    def setUp(self):
        super().setUp()
        env = patch.dict("os.environ", {"DJANGO_PUBLIC_HOST": HOST, "LGZ_MP_LIVE_WEBHOOK_SECRET": SECRET})
        env.start()
        self.addCleanup(env.stop)
        self.client = Client(HTTP_HOST=HOST, enforce_csrf_checks=True)

    def hook(self, signature=None):
        request_id, ts = "request-test-123", "1730000000000"
        digest = hmac.new(SECRET.encode(), f"id:{PID};request-id:{request_id};ts:{ts};".encode(),
                          hashlib.sha256).hexdigest()
        return self.client.post(reverse("mp_live_webhook") + "?data.id=" + PID,
            data="{}", content_type="application/json", secure=True, HTTP_X_REQUEST_ID=request_id,
            HTTP_X_SIGNATURE=f"ts={ts},v1={signature or digest}")

    def test_signed_notification_confirms_without_delivery_and_handles_retry(self):
        for _ in range(2):
            self.assertEqual(self.hook().status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PAID)
        self.assertEqual(self.order.delivery_status, CustomerOrder.Delivery.WAITING)
        self.payment["status"] = "refunded"
        self.assertEqual(self.hook().status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.REFUNDED)
        self.assertEqual(self.order.delivery_status, CustomerOrder.Delivery.ISSUE)

    def test_unsigned_or_test_payment_cannot_confirm(self):
        self.assertEqual(self.hook("0" * 64).status_code, 401)
        self.get_mock.assert_not_called()
        self.payment["live_mode"] = False
        self.assertEqual(self.hook().status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PENDING)

    def test_no_checkout_when_switch_is_off(self):
        with self.settings(LGZ_PUBLIC_CHECKOUT=False):
            response = self.client.get(reverse("checkout_review"), secure=True)
        self.assertEqual(response.status_code, 404)
        self.get_mock.assert_not_called()

    def test_prepare_uses_saved_price_and_links_preference_without_charging(self):
        from django.test import RequestFactory
        from . import live_checkout
        order = self.make_order()
        order.provider_preference = ""
        order.save(update_fields=["provider_preference"])
        CustomerOrderItem.objects.create(order=order, product_name="Produto", quantity=1, unit_price="9.99")
        request = RequestFactory().get("/", secure=True, HTTP_HOST=HOST)
        pref = "fake-pref-001"
        url = "https://www.mercadopago.com.br/checkout/v1/redirect?pref_id=" + pref
        with patch.object(live, "_post_preference", return_value={"id": pref, "init_point": url,
                "external_reference": str(order.reference), "collector_id": SELLER}) as post:
            self.assertEqual(live_checkout.prepare(order, request), url)
            payload = post.call_args.args[1]
            self.assertEqual(payload["items"][0]["unit_price"], 9.99)
            self.assertEqual(payload["external_reference"], str(order.reference))
            self.assertIn("https://" + HOST + reverse("mp_live_webhook"), payload["notification_url"])
            order.refresh_from_db()
            self.assertEqual(order.provider_preference, pref)
            self.assertEqual(order.payment_status, CustomerOrder.Payment.PENDING)
            self.assertEqual(live_checkout.prepare(order, request), url)
            post.assert_called_once()
