import json
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .discord_config import DiscordConfig,DISCORD_LOCAL_CALLBACK
from .models import DiscordCustomer, MinecraftLink, MinecraftLinkCode

KEY="a"*64
GUILD="100000000000000002"
CONF=DiscordConfig("100000000000000001","",GUILD,DISCORD_LOCAL_CALLBACK,"",True)

@override_settings(DEBUG=True)
class MinecraftLinkTests(TestCase):
    def setUp(self):
        self.player=DiscordCustomer.objects.create(discord_id="100000000000000003",username="conta-teste",guild_id=GUILD,membership="member",checked_at=timezone.now())
        self.client=Client(HTTP_HOST="127.0.0.1:8077")
        p=patch("customers.minecraft_link.get_config",return_value=CONF)
        p.start()
        self.addCleanup(p.stop)
        k=patch("customers.minecraft_link.bridge_key",return_value=KEY)
        self.key_mock=k.start()
        self.addCleanup(k.stop)
        self.issue=reverse("customer:minecraft_issue")
        self.redeem=reverse("customer:minecraft_redeem")
        self.as_customer(self.player)

    def as_customer(self,customer):
        s=self.client.session
        s["lgz_discord_customer"]=customer.pk
        s.save()

    def new_code(self):
        r=self.client.post(self.issue)
        self.assertEqual(r.status_code,200)
        code=r.context["code"]
        self.assertRegex(code,r"^[A-Z2-9]{5}-[A-Z2-9]{5}$")
        self.assertIn("no-store",r.headers["Cache-Control"])
        raw=MinecraftLinkCode.objects.get(customer=self.player).digest
        self.assertNotEqual(raw,code)
        self.assertNotIn(code,str(dict(self.client.session)))
        return code

    def submit(self,code,nick="JogadorTeste",player_uuid=None,key=KEY,**extra):
        return self.client.post(self.redeem,data=json.dumps({"code":code,"nickname":nick,"player_uuid":str(player_uuid or uuid4())}),content_type="application/json",HTTP_AUTHORIZATION="Bearer "+key,**extra)

    def test_member_generates_code_and_plugin_saves_real_identity(self):
        code=self.new_code()
        uid=uuid4()
        self.assertEqual(self.submit(code,player_uuid=uid).status_code,200)
        link=MinecraftLink.objects.get()
        self.assertEqual((link.customer_id,link.player_name,link.player_uuid),(self.player.pk,"JogadorTeste",uid))
        self.assertIsNotNone(MinecraftLinkCode.objects.get().used_at)
        self.assertContains(self.client.get(reverse("customer:minecraft")),"JogadorTeste")
        self.assertEqual(self.submit(code,"Outro",uuid4()).status_code,404)
        self.assertEqual(self.client.post(self.issue).status_code,409)

    def test_invalid_service_wrong_network_and_expired_are_denied(self):
        code=self.new_code()
        self.assertEqual(self.submit(code,key="b"*64).status_code,401)
        self.assertEqual(self.submit(code,REMOTE_ADDR="192.0.2.45").status_code,403)
        self.assertEqual(self.submit(code,nick="NomeInvalido;").status_code,400)
        MinecraftLinkCode.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.submit(code).status_code,404)
        self.assertFalse(MinecraftLink.objects.exists())

    def test_requires_reconfirmed_discord_membership(self):
        code=self.new_code()
        DiscordCustomer.objects.filter(pk=self.player.pk).update(checked_at=timezone.now()-timedelta(minutes=16))
        self.assertEqual(self.submit(code).json()["error"],"refresh_discord")
        self.assertEqual(self.client.post(self.issue).status_code,403)

    def test_cannot_reassign_a_nick_between_discord_accounts(self):
        other=DiscordCustomer.objects.create(discord_id="100000000000000004",username="outro",guild_id=GUILD,membership="member",checked_at=timezone.now())
        uid=uuid4()
        MinecraftLink.objects.create(customer=other,player_name="jogadorteste",player_uuid=uid,verified_at=timezone.now())
        code=self.new_code()
        self.assertEqual(self.submit(code).json()["error"],"player_already_linked")
        self.assertEqual(self.submit(code,nick="OutroNome",player_uuid=uid).json()["error"],"player_already_linked")
        self.assertEqual(MinecraftLink.objects.count(),1)

    def test_browser_post_csrf_and_closed_bridge(self):
        self.assertEqual(self.client.get(self.issue).status_code,405)
        self.assertEqual(self.client.get(self.redeem).status_code,405)
        strict=Client(enforce_csrf_checks=True,HTTP_HOST="127.0.0.1:8077")
        self.assertEqual(strict.post(self.issue).status_code,403)
        self.key_mock.return_value=""
        self.assertEqual(self.client.post(self.issue).status_code,503)
        self.assertContains(self.client.get(reverse("customer:minecraft")),"Integração pendente")
        self.assertFalse(MinecraftLinkCode.objects.exists())

    def test_reissue_invalidates_previous_code(self):
        old=self.new_code()
        self.assertEqual(self.client.post(self.issue).status_code,429)
        MinecraftLinkCode.objects.update(issued_at=timezone.now()-timedelta(seconds=9))
        new=self.new_code()
        self.assertNotEqual(old,new)
        self.assertEqual(self.submit(old).status_code,404)
        self.assertEqual(self.submit(new).status_code,200)
