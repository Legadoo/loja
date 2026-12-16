from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="DiscordCustomer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("discord_id", models.CharField(max_length=20, unique=True)),
                ("username", models.CharField(max_length=64)),
                ("display_name", models.CharField(blank=True, max_length=100)),
                ("avatar_hash", models.CharField(blank=True, max_length=48)),
                ("guild_id", models.CharField(blank=True, max_length=20)),
                ("membership", models.CharField(choices=[("member","Membro confirmado"),("outside","Fora do servidor"),("pending","Entrada pendente"),("unknown","Não confirmado")], default="unknown", max_length=12)),
                ("checked_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"verbose_name":"cliente Discord","verbose_name_plural":"clientes Discord"},
        ),
    ]
