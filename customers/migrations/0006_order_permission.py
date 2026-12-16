from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("customers", "0005_checkout_test")]
    operations = [migrations.AlterModelOptions(name="customerorder", options={
        "ordering": ["-created_at", "-pk"],
        "permissions": [("reconcile_test_payment", "Pode consultar e conciliar pagamento de teste")],
    })]
