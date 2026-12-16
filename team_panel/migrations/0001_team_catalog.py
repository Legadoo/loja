from django.db import migrations

def make_group(apps, schema_editor):
    db = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    group, _ = Group.objects.using(db).get_or_create(name="Gestores da Loja")
    content_type, _ = ContentType.objects.using(db).get_or_create(app_label="shop", model="product")
    for action, name in [("add", "Can add product"), ("change", "Can change product"), ("view", "Can view product")]:
        permission, _ = Permission.objects.using(db).get_or_create(content_type=content_type, codename=f"{action}_product", defaults={"name": name})
        group.permissions.add(permission)

class Migration(migrations.Migration):
    dependencies = [("auth", "0012_alter_user_first_name_max_length"), ("shop", "0001_initial")]
    operations = [migrations.RunPython(make_group, migrations.RunPython.noop)]
