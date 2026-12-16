from django.db import migrations


def grant(apps, schema_editor):
    db = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    group = Group.objects.using(db).get(name="Gestores da Loja")
    content_type, _ = ContentType.objects.using(db).get_or_create(app_label="customers", model="customerorder")
    for codename, label in (("view_customerorder", "Can view customer order"),
                            ("reconcile_test_payment", "Pode consultar e conciliar pagamento de teste")):
        perm, _ = Permission.objects.using(db).get_or_create(content_type=content_type, codename=codename, defaults={"name": label})
        group.permissions.add(perm)


def revoke(apps, schema_editor):
    db = schema_editor.connection.alias
    group = apps.get_model("auth", "Group").objects.using(db).filter(name="Gestores da Loja").first()
    perms = apps.get_model("auth", "Permission").objects.using(db).filter(
        content_type__app_label="customers", content_type__model="customerorder",
        codename__in=("view_customerorder", "reconcile_test_payment"))
    if group is not None:
        group.permissions.remove(*perms)


class Migration(migrations.Migration):
    dependencies = [("team_panel", "0001_team_catalog"), ("customers", "0006_order_permission")]
    operations = [migrations.RunPython(grant, revoke)]
