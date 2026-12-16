from decimal import Decimal
from django.test import Client, TestCase
from django.urls import reverse

from .models import CustomerOrder,CustomerOrderItem,DiscordCustomer

class AccountDetailsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer=DiscordCustomer.objects.create(discord_id="100000000000000003",username="cliente")
        cls.other=DiscordCustomer.objects.create(discord_id="100000000000000004",username="outro",contact_email="outro@example.test")
        cls.order=CustomerOrder.objects.create(customer=cls.customer,amount=Decimal("44.00"),payment_status="paid",delivery_nickname="ContaTeste")
        CustomerOrderItem.objects.create(order=cls.order,product_name="Pacote de demonstração",quantity=2,unit_price=Decimal("22.00"))
        cls.other_order=CustomerOrder.objects.create(customer=cls.other,amount=Decimal("39.90"))

    def sign_customer(self,client=None):
        client=client or self.client
        session=client.session
        session["lgz_discord_customer"]=self.customer.pk
        session.save()

    def test_purchase_history_is_private(self):
        listing=reverse("customer:orders")
        detail=reverse("customer:order_detail",args=[self.order.reference])
        self.assertRedirects(self.client.get(listing),reverse("customer:home"))
        self.assertRedirects(self.client.get(detail),reverse("customer:home"))
        self.sign_customer()
        list_response=self.client.get(listing)
        self.assertContains(list_response,self.order.short_reference)
        self.assertNotContains(list_response,self.other_order.short_reference)
        own=self.client.get(detail)
        self.assertContains(own,"Pacote de demonstração")
        self.assertContains(own,"R$ 44,00")
        self.assertContains(own,"ContaTeste")
        self.assertIn("no-store",own.headers["Cache-Control"])
        self.assertEqual(self.client.get(reverse("customer:order_detail",args=[self.other_order.reference])).status_code,404)

    def test_contact_is_optional_and_not_an_authentication_identity(self):
        page=reverse("customer:contact")
        self.sign_customer()
        self.assertContains(self.client.get(page),"O Discord gerencia sua senha")
        self.assertEqual(self.client.post(page,{"email":"inválido"}).status_code,200)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.contact_email,"")
        self.assertRedirects(self.client.post(page,{"email":"lucas@example.test","customer_id":self.other.pk}),page)
        self.customer.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.customer.contact_email,"lucas@example.test")
        self.assertEqual(self.other.contact_email,"outro@example.test")
        self.assertEqual(self.customer.username,"cliente")
        self.assertRedirects(self.client.post(page,{"email":""}),page)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.contact_email,"")

    def test_contact_post_requires_csrf(self):
        c=Client(enforce_csrf_checks=True)
        self.sign_customer(c)
        self.assertEqual(c.post(reverse("customer:contact"),{"email":"teste@example.test"}).status_code,403)
