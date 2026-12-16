from django.apps import AppConfig

class CustomerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "customers"
    verbose_name = "Contas de clientes"
