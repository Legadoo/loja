from django.urls import path
from . import views, checkout, live_webhook

urlpatterns = [
    path("pagamentos/mercado-pago/<uuid:reference>/pagar/", checkout.pay_live, name="mp_live_pay"),
    path("pagamentos/mercado-pago/webhook/", live_webhook.payment_webhook, name="mp_live_webhook"),
    path("", views.home, name="home"),
    path("loja/", views.catalog, name="catalog"),
    path("cash/", views.cash, name="cash"),
    path("discord/", views.discord, name="discord"),
    path("discord/status/", views.discord_status, name="discord_status"),
    path("suporte/", views.support, name="support"),
    path("checkout/carrinho/", checkout.start, name="checkout_start"),
    path("checkout/", checkout.review, name="checkout_review"),
    path("checkout/confirmar/", checkout.confirm, name="checkout_confirm"),
    path("checkout/teste/<uuid:reference>/simular/", checkout.simulate, name="checkout_simulate"),
    path("checkout/mercado-pago/<uuid:reference>/<slug:action>/", checkout.mp_action, name="checkout_mp"),
    path("produto/<slug:slug>/", views.product_detail, name="product_detail"),
]
