from django.db import migrations, models
import django.db.models.deletion
import django.db.models.functions.text

class Migration(migrations.Migration):
    dependencies=[("customers","0001_initial")]
    operations=[
        migrations.CreateModel(
            name="MinecraftLink",
            fields=[
                ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
                ("player_uuid",models.UUIDField(unique=True)),
                ("player_name",models.CharField(max_length=16)),
                ("verified_at",models.DateTimeField()),
                ("customer",models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name="minecraft_link",to="customers.discordcustomer")),
            ],
            options={"constraints":[models.UniqueConstraint(django.db.models.functions.text.Lower("player_name"),name="lgz_mc_unique_linked_player_name")]},
        ),
        migrations.CreateModel(
            name="MinecraftLinkCode",
            fields=[
                ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
                ("digest",models.CharField(max_length=64,unique=True)),
                ("issued_at",models.DateTimeField()),
                ("expires_at",models.DateTimeField()),
                ("used_at",models.DateTimeField(blank=True,null=True)),
                ("customer",models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name="minecraft_code",to="customers.discordcustomer")),
            ],
        ),
    ]
