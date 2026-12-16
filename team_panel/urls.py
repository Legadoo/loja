from django.urls import path
from . import views, account_tools, orders

app_name = "team_panel"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("entrar/", views.sign_in, name="login"),
    path("sair/", views.sign_out, name="logout"),
    path("minha-senha/", account_tools.password, name="own_password"),
    path("vinculos-minecraft/", account_tools.minecraft_links, name="minecraft_links"),
    path("vinculos-minecraft/<int:pk>/remover/", account_tools.unlink_minecraft, name="minecraft_unlink"),
    path("pedidos/", orders.order_list, name="orders"),
    path("pedidos/<uuid:reference>/", orders.detail, name="order_detail"),
    path("pedidos/<uuid:reference>/consultar/", orders.reconcile, name="order_reconcile"),
    path("produtos/novo/", views.product_create, name="product_create"),
    path("produtos/<int:pk>/editar/", views.product_edit, name="product_edit"),
    path("produtos/<int:pk>/publicacao/", views.product_publish, name="product_publish"),
]
