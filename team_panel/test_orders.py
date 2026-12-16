from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from customers.models import CustomerOrder, DiscordCustomer


class OrderPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = DiscordCustomer.objects.create(discord_id="100000000000000021", username="ficticio", contact_email="privado@example.test")
        cls.order = CustomerOrder.objects.create(customer=u, amount=Decimal("10.00"), checkout_backend="mp_test",
                                                 provider_preference="123-test-pref")
        cls.order.items.create(product_name="Produto QA", quantity=1, unit_price=cls.order.amount)
        cls.sim = CustomerOrder.objects.create(customer=u, amount=Decimal("1.00"), checkout_backend="local_test",
                                               payment_status=CustomerOrder.Payment.PAID)
        cls.manager = get_user_model().objects.create_user(username="gestor")
        cls.manager.groups.add(Group.objects.get(name="Gestores da Loja"))
        cls.other = get_user_model().objects.create_user(username="outra-equipe", is_staff=True)

    def test_order_list_roles_and_filters(self):
        url = reverse("team_panel:orders")
        self.assertRedirects(self.client.get(url), reverse("team_panel:login"))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.manager)
        r = self.client.get(url, {"status":"pending", "modo":"test", "q":self.order.short_reference})
        self.assertContains(r, self.order.short_reference)
        self.assertNotContains(r, self.sim.short_reference)
        detail = self.client.get(reverse("team_panel:order_detail",args=[self.order.reference]))
        self.assertContains(detail, "Produto QA")
        self.assertNotContains(detail, "privado@example.test")

    def test_reconcile_test_guard_protects_simulated_orders_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.manager)
        route = reverse("team_panel:order_reconcile", args=[self.order.reference])
        self.assertEqual(client.get(route).status_code, 405)
        self.assertEqual(client.post(route).status_code, 403)
        self.client.force_login(self.manager)
        with patch("team_panel.orders.checkout.test_mode", return_value="mp_test"), patch("team_panel.orders.mercado_pago.refresh_result", return_value="pending") as gateway:
            self.assertEqual(self.client.post(route, {"payment_id":"12345"}).status_code, 302)
            gateway.assert_called_once()
            self.assertEqual(gateway.call_args.kwargs["payment_id"], "12345")
            self.assertEqual(self.client.post(reverse("team_panel:order_reconcile",args=[self.sim.reference])).status_code, 404)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, CustomerOrder.Payment.PENDING)
        self.assertEqual(self.order.delivery_status, CustomerOrder.Delivery.WAITING)
