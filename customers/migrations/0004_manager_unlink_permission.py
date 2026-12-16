from django.db import migrations

def grant_emergency_permission(apps, schema_editor):
    db=schema_editor.connection.alias
    ContentType=apps.get_model("contenttypes","ContentType")
    Permission=apps.get_model("auth","Permission")
    Group=apps.get_model("auth","Group")
    content_type,_=ContentType.objects.using(db).get_or_create(app_label="customers",model="minecraftlink")
    permission,_=Permission.objects.using(db).get_or_create(content_type=content_type,codename="emergency_unlink_minecraft",defaults={"name":"Pode remover vínculo Minecraft em emergência"})
    group=Group.objects.using(db).get(name="Gestores da Loja")
    group.permissions.add(permission)

def revoke_emergency_permission(apps, schema_editor):
    db=schema_editor.connection.alias
    group=apps.get_model("auth","Group").objects.using(db).filter(name="Gestores da Loja").first()
    Permission=apps.get_model("auth","Permission")
    perm=Permission.objects.using(db).filter(content_type__app_label="customers",content_type__model="minecraftlink",codename="emergency_unlink_minecraft").first()
    if group and perm:
        group.permissions.remove(perm)

class Migration(migrations.Migration):
    dependencies=[("customers","0003_account_and_emergency"),("team_panel","0001_team_catalog")]
    operations=[migrations.RunPython(grant_emergency_permission,revoke_emergency_permission)]
