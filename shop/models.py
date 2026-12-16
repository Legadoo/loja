from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.urls import reverse

ORIGINAL_CASH_ART = {
    "shop/images/cash-1000.jpg": ("cash-1000.png", "demo-cash-1000"),
    "shop/images/cash-2500.jpg": ("cash-2500.png", "demo-cash-2500"),
    "shop/images/cash-5000.jpg": ("cash-5000.png", "demo-cash-5000"),
    "shop/images/cash-10000.jpg": ("cash-10000.png", "demo-cash-10000"),
}

class Product(models.Model):
    class Category(models.TextChoices):
        VIRTUAL_CASH = "cash", "Cash"
        VIP = "vips", "VIPs"
        TAG = "tags", "Tags"
        KEY = "chaves", "Chaves"
        KIT = "kits", "Kits"
        UTILITY = "utilitarios", "Utilitários"
        COSMETIC = "cosmeticos", "Cosméticos"
        PET = "pets", "Pets"
        SPECIAL = "especiais", "Itens especiais"

    class Realm(models.TextChoices):
        SURVIVAL = "survival", "Survival"
        RANKUP = "rankup", "RankUP"
        NETWORK = "network", "Rede inteira"

    name = models.CharField("nome", max_length=100)
    slug = models.SlugField("identificador na URL", max_length=120, unique=True)
    description = models.TextField("descrição", max_length=2000, blank=True)
    price = models.DecimalField("preço (R$)", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    old_price = models.DecimalField("preço anterior (R$)", max_digits=10, decimal_places=2, blank=True, null=True, validators=[MinValueValidator(Decimal("0.01"))])
    category = models.CharField("categoria", max_length=20, choices=Category.choices)
    realm = models.CharField("servidor", max_length=20, choices=Realm.choices)
    image = models.ImageField("imagem do produto", upload_to="produtos/%Y/%m/", blank=True)
    demo_image = models.CharField("arte demonstrativa", max_length=160, blank=True, editable=False)
    badge = models.CharField("selo", max_length=40, blank=True)
    active = models.BooleanField("publicado", default=False, db_index=True)
    featured = models.BooleanField("destaque na página inicial", default=False)
    popularity = models.PositiveIntegerField("prioridade no catálogo", default=0)
    cash_amount = models.PositiveIntegerField("quantidade de Cash", default=0)
    cash_bonus = models.PositiveIntegerField("Cash bônus", default=0)

    class Meta:
        verbose_name = "produto"
        verbose_name_plural = "produtos"
        ordering = ["-popularity", "name", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gt=0), name="lgz_positive_price"),
            models.CheckConstraint(condition=models.Q(old_price__isnull=True) | models.Q(old_price__gt=models.F("price")), name="lgz_valid_old_price"),
            models.CheckConstraint(condition=models.Q(category="cash", cash_amount__gt=0) | (~models.Q(category="cash") & models.Q(cash_amount=0, cash_bonus=0)), name="lgz_valid_cash_amount"),
        ]

    def clean(self):
        errors = {}
        if self.old_price is not None and self.price is not None and self.old_price <= self.price:
            errors["old_price"] = "O preço anterior deve ser maior que o preço atual."
        if self.category == self.Category.VIRTUAL_CASH and not self.cash_amount:
            errors["cash_amount"] = "Informe a quantidade de Cash deste pacote."
        elif self.category != self.Category.VIRTUAL_CASH and (self.cash_amount or self.cash_bonus):
            errors["cash_amount"] = "A quantidade e o bônus só se aplicam à categoria Cash."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("product_detail", kwargs={"slug": self.slug})

    @property
    def image_url(self):
        if self.image:
            return self.image.url
        if matched := ORIGINAL_CASH_ART.get(self.demo_image):
            return static(f"shop/images/original/{matched[0]}")
        return static(self.demo_image) if self.demo_image else ""

    @property
    def demo_art_class(self):
        match = None if self.image else ORIGINAL_CASH_ART.get(self.demo_image)
        return match[1] if match else ""

    @property
    def storefront_image_url(self):
        # Nos PDFs de Início e Loja, o card de 10.000 Cash usa a arte do aldeão.
        # A página Comprar Cash usa a arte própria de cada pacote.
        if not self.image and self.demo_image == "shop/images/cash-10000.jpg":
            return static("shop/images/original/cash-2500.png")
        return self.image_url

    @property
    def storefront_art_class(self):
        if not self.image and self.demo_image == "shop/images/cash-10000.jpg":
            return "demo-cash-2500 demo-cash-villager"
        return self.demo_art_class

    @staticmethod
    def _br(value):
        return format(value, ",.2f").translate(str.maketrans(",.", ".,"))

    @property
    def price_brl(self):
        return "R$ " + self._br(self.price)

    @property
    def old_price_brl(self):
        return "R$ " + self._br(self.old_price) if self.old_price is not None else ""

    @property
    def cash_label(self):
        return format(self.cash_amount, ",").replace(",", ".")

    @property
    def bonus_label(self):
        return format(self.cash_bonus, ",").replace(",", ".")
