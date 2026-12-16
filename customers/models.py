from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

class DiscordCustomer(models.Model):
    class Membership(models.TextChoices):
        VERIFIED = "member", "Membro confirmado"
        OUTSIDE = "outside", "Fora do servidor"
        PENDING = "pending", "Entrada pendente"
        UNKNOWN = "unknown", "Não confirmado"

    discord_id = models.CharField(max_length=20, unique=True)
    username = models.CharField(max_length=64)
    display_name = models.CharField(max_length=100, blank=True)
    contact_email = models.EmailField("e-mail de contato", blank=True)
    avatar_hash = models.CharField(max_length=48, blank=True)
    guild_id = models.CharField(max_length=20, blank=True)
    membership = models.CharField(max_length=12, choices=Membership.choices, default=Membership.UNKNOWN)
    checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cliente Discord"
        verbose_name_plural = "clientes Discord"

    @property
    def name(self):
        return self.display_name or self.username

    @property
    def avatar_url(self):
        if self.avatar_hash:
            return f"https://cdn.discordapp.com/avatars/{self.discord_id}/{self.avatar_hash}.png?size=128"
        return ""

class MinecraftLink(models.Model):
    customer = models.OneToOneField(DiscordCustomer,on_delete=models.CASCADE,related_name="minecraft_link")
    player_uuid = models.UUIDField(unique=True)
    player_name = models.CharField(max_length=16)
    verified_at = models.DateTimeField()

    class Meta:
        constraints=[models.UniqueConstraint(Lower("player_name"),name="lgz_mc_unique_linked_player_name")]
        permissions=[("emergency_unlink_minecraft","Pode remover vínculo Minecraft em emergência")]

class MinecraftLinkCode(models.Model):
    customer = models.OneToOneField(DiscordCustomer,on_delete=models.CASCADE,related_name="minecraft_code")
    digest = models.CharField(max_length=64,unique=True)
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(blank=True,null=True)

def _br(money):
    return "R$ "+format(money,",.2f").translate(str.maketrans(",.",".,"))


class MinecraftUnlinkAudit(models.Model):
    customer=models.ForeignKey(DiscordCustomer,null=True,on_delete=models.SET_NULL,related_name="minecraft_unlinks")
    operator=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.SET_NULL,related_name="lgz_minecraft_unlinks")
    operator_name=models.CharField(max_length=150,blank=True)
    released_link_id=models.PositiveBigIntegerField(unique=True)
    player_uuid=models.UUIDField()
    player_name=models.CharField(max_length=16)
    reason=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)

    class Meta:
        ordering=["-created_at","-pk"]


class CustomerOrder(models.Model):
    class Payment(models.TextChoices):
        PENDING="pending","Aguardando pagamento"
        PAID="paid","Pago"
        CANCELED="canceled","Cancelado"
        REFUNDED="refunded","Estornado"

    class Delivery(models.TextChoices):
        WAITING="waiting","Ainda não entregue"
        PROCESSING="processing","Em processamento"
        DELIVERED="delivered","Entregue"
        ISSUE="issue","Requer atenção"

    customer=models.ForeignKey(DiscordCustomer,on_delete=models.PROTECT,related_name="orders")
    reference=models.UUIDField(default=uuid4,unique=True,editable=False)
    amount=models.DecimalField(max_digits=12,decimal_places=2)
    payment_status=models.CharField(max_length=12,choices=Payment.choices,default=Payment.PENDING)
    delivery_status=models.CharField(max_length=12,choices=Delivery.choices,default=Delivery.WAITING)
    delivery_nickname=models.CharField(max_length=16,blank=True)
    delivery_player_uuid=models.UUIDField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)
    paid_at=models.DateTimeField(null=True,blank=True)
    checkout_key = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    checkout_backend = models.CharField(max_length=12, blank=True, editable=False)
    provider_preference = models.CharField(max_length=100, blank=True, editable=False)
    provider_url = models.URLField(max_length=600, blank=True, editable=False)
    provider_claimed_at = models.DateTimeField(null=True, blank=True, editable=False)
    provider_payment_id = models.CharField(max_length=20, null=True, blank=True, unique=True, editable=False)

    provider_seller_id = models.CharField(max_length=20, blank=True, editable=False)

    class Meta:
        ordering=["-created_at","-pk"]
        permissions = [("reconcile_test_payment", "Pode consultar e conciliar pagamento de teste")]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="lgz_customer_order_amount_valid"),
            models.UniqueConstraint(fields=["provider_preference"],
                condition=Q(checkout_backend="mp_orders") & ~Q(provider_preference=""),
                name="lgz_unique_mp_test_order_id"),
            models.CheckConstraint(condition=(
                ~Q(delivery_status__in=["processing", "delivered"])
                | (Q(checkout_backend="mp_live", provider_payment_id__isnull=False, paid_at__isnull=False)
                   & ~Q(provider_seller_id="")
                   & (Q(payment_status="paid") | Q(delivery_status="delivered", payment_status="refunded")))
            ), name="lgz_delivery_requires_live_payment"),
        ]

    @property
    def is_test_order(self):
        return self.checkout_backend in {"mp_test", "local_test", "mp_orders"}

    @property
    def short_reference(self):
        return self.reference.hex[:12].upper()

    @property
    def amount_brl(self):
        return _br(self.amount)


class CustomerOrderItem(models.Model):
    order=models.ForeignKey(CustomerOrder,on_delete=models.CASCADE,related_name="items")
    product_name=models.CharField(max_length=120)
    quantity=models.PositiveIntegerField()
    unit_price=models.DecimalField(max_digits=12,decimal_places=2)

    class Meta:
        ordering=["pk"]
        constraints=[
            models.CheckConstraint(condition=Q(quantity__gte=1),name="lgz_customer_order_item_qty_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0),name="lgz_customer_order_item_price_valid"),
        ]

    @property
    def unit_price_brl(self):
        return _br(self.unit_price)

    @property
    def subtotal_brl(self):
        return _br(self.unit_price*self.quantity)
