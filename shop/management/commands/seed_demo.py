from decimal import Decimal
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from shop.models import Product

class Command(BaseCommand):
    help = "Cria produtos fictícios sem substituir produtos existentes."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("O catálogo de demonstração só pode ser criado no modo local.")
        rows = [
            ("cash-1000", "1.000 Cash", "Escolha 1.000 Cash para adicionar à conta.", "17.90", "cash", "network", 1000, 100, "", 10, False),
            ("cash-2500", "2.500 Cash", "Escolha 2.500 Cash para adicionar à conta.", "39.90", "cash", "network", 2500, 250, "Mais vendido", 20, False),
            ("cash-5000", "5.000 Cash", "Escolha 5.000 Cash para adicionar à conta.", "69.90", "cash", "network", 5000, 500, "", 30, False),
            ("cash-10000", "10.000 Cash", "Mais liberdade para desbloquear recursos especiais.", "129.90", "cash", "network", 10000, 1000, "+1.000 bônus", 100, True),
            ("fly", "/Fly", "Voe livremente e explore novas paisagens no servidor.", "4.99", "utilitarios", "survival", 0, 0, "Mais vendido", 95, True),
            ("vip-supremo", "VIP Supremo - 30 dias", "Benefícios de demonstração por 30 dias.", "79.99", "vips", "rankup", 0, 0, "Supremo", 90, True),
            ("pet-allay", "Pet Allay", "Um pequeno companheiro para sua jornada.", "9.99", "pets", "survival", 0, 0, "", 85, True),
        ]
        count = 0
        for slug, name, description, price, category, realm, amount, bonus, badge, popularity, featured in rows:
            _, created = Product.objects.get_or_create(slug=slug, defaults={
                "name": name, "description": description, "price": Decimal(price),
                "category": category, "realm": realm, "cash_amount": amount, "cash_bonus": bonus,
                "badge": badge, "popularity": popularity, "featured": featured, "active": True,
                "demo_image": f"shop/images/{slug}.jpg",
            })
            count += int(created)
        self.stdout.write(self.style.SUCCESS(f"{count} produto(s) demonstrativo(s) criado(s)."))
