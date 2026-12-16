from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import Product

class StoreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            call_command("seed_demo")
        Product.objects.create(name="Rascunho", slug="rascunho", price=Decimal("1"), category="pets", realm="survival")

    def test_entry_pages(self):
        for name in ("home", "catalog", "cash", "discord", "support"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertEqual(self.client.get(reverse("product_detail", args=["fly"])).status_code, 200)

    def test_published_only_and_sort(self):
        response = self.client.get(reverse("catalog"), {"realm": "survival", "sort": "preco-desc"})
        self.assertEqual([p.slug for p in response.context["products"]], ["pet-allay", "fly"])
        self.assertEqual(self.client.get(reverse("product_detail", args=["rascunho"])).status_code, 404)
        response = self.client.get(reverse("catalog"), {"q": "Supremo", "category": "vips"})
        self.assertEqual([p.slug for p in response.context["products"]], ["vip-supremo"])
        response = self.client.get(reverse("catalog"), {"realm": "?", "sort": "?", "category": "?"})
        self.assertEqual(len(response.context["products"]), 7)

    def test_cash_uses_catalog_price(self):
        packs = list(self.client.get(reverse("cash")).context["cash_products"])
        self.assertEqual([p.cash_amount for p in packs], [1000, 2500, 5000, 10000])
        self.assertEqual(packs[-1].price, Decimal("129.90"))
        self.assertEqual(packs[-1].price_brl, "R$ 129,90")

    def test_seed_does_not_overwrite(self):
        Product.objects.filter(slug="fly").update(price=Decimal("5.99"))
        with override_settings(DEBUG=True):
            call_command("seed_demo")
        self.assertEqual(Product.objects.get(slug="fly").price, Decimal("5.99"))

    def test_admin_requires_permission_and_can_publish(self):
        user_model = get_user_model()
        route = reverse("admin:shop_product_add")
        self.assertEqual(self.client.get(route).status_code, 302)
        self.client.force_login(user_model.objects.create_user(username="leitor", is_staff=True))
        self.assertEqual(self.client.get(route).status_code, 403)
        self.client.force_login(user_model.objects.create_superuser(username="gerente"))
        self.assertEqual(self.client.get(route).status_code, 200)
        response = self.client.post(route, {
            "name": "Produto novo", "slug": "produto-novo", "description": "Exemplo",
            "category": "pets", "realm": "survival", "price": "15.90",
            "cash_amount": "0", "cash_bonus": "0", "active": "on", "popularity": "0",
            "_save": "Salvar",
        })
        self.assertEqual(response.status_code, 302, getattr(response.context["adminform"].form, "errors", "") if response.status_code == 200 else "")
        self.assertEqual(self.client.get(reverse("product_detail", args=["produto-novo"])).status_code, 200)
