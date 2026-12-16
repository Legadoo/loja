from django.urls import path
from . import views, minecraft_link, account_details

app_name = "customer"
urlpatterns = [
    path("", views.account, name="home"),
    path("discord/entrar/", views.start, name="start"),
    path("discord/retorno/", views.callback, name="callback"),
    path("sair/", views.signout, name="logout"),
    path("dados/", account_details.contact, name="contact"),
    path("compras/", account_details.order_list, name="orders"),
    path("compras/<uuid:reference>/", account_details.order_detail, name="order_detail"),
    path("minecraft/", minecraft_link.page, name="minecraft"),
    path("minecraft/gerar/", minecraft_link.issue, name="minecraft_issue"),
    path("minecraft/confirmar/", minecraft_link.redeem, name="minecraft_redeem"),
]
