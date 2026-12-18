import base64
import hashlib
from datetime import timedelta
from uuid import UUID
from urllib.parse import parse_qs,urlsplit
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client,SimpleTestCase,TestCase,override_settings
from django.urls import reverse
from django.utils import timezone

from . import provider
from .discord_config import DISCORD_LOCAL_CALLBACK,DiscordConfig,build_config,valid_invite
from .models import DiscordCustomer, MinecraftLink

CONFIG=DiscordConfig("100000000000000001","test-config-secret-only", "100000000000000002",DISCORD_LOCAL_CALLBACK, "https://discord.gg/test-invite")
PROFILE={"discord_id":"100000000000000003","username":"teste-cliente","display_name":"Cliente Exemplo","avatar_hash":""}
HOST="127.0.0.1:8077"

@override_settings(DEBUG=True)
class CustomerFlowTests(TestCase):
    def setUp(self):
        self.client=Client(HTTP_HOST=HOST)
        p=patch("customers.views.get_config",return_value=CONFIG)
        self.config=p.start()
        self.addCleanup(p.stop)
        i=patch("customers.views.invite_url",return_value=CONFIG.invite_url)
        i.start()
        self.addCleanup(i.stop)

    def start(self):
        result=self.client.post(reverse("customer:start"))
        self.assertEqual(result.status_code,302)
        url=urlsplit(result.url)
        self.assertEqual((url.scheme,url.netloc,url.path),("https","discord.com","/oauth2/authorize"))
        p=parse_qs(url.query)
        self.assertEqual(p["scope"],["identify guilds.members.read"])
        self.assertEqual(p["redirect_uri"],[CONFIG.redirect_uri])
        self.assertEqual(p["code_challenge_method"],["S256"])
        self.assertNotIn(CONFIG.client_secret,result.url)
        record=self.client.session["lgz_discord_oauth"]
        challenge=base64.urlsafe_b64encode(hashlib.sha256(record["verifier"].encode()).digest()).decode().rstrip("=")
        self.assertEqual(p["code_challenge"],[challenge])
        return p["state"][0]

    def login_customer(self,status):
        state=self.start()
        with patch("customers.provider.exchange_code",return_value="transient-api-access-token") as exchange, patch("customers.provider.current_user",return_value=PROFILE), patch("customers.provider.membership",return_value=status) as membership:
            reply=self.client.get(reverse("customer:callback"),{"state":state,"iss":provider.ISSUER,"code":"single-use-authorization-code"},follow=True)
        exchange.assert_called_once()
        membership.assert_called_once_with("transient-api-access-token",CONFIG.guild_id)
        self.assertNotIn("lgz_discord_oauth",self.client.session)
        self.assertNotIn("transient-api-access-token",str(dict(self.client.session)))
        self.assertNotContains(reply,"single-use-authorization-code")
        return reply

    @override_settings(LGZ_MINECRAFT_LOGIN_REQUIRED=True)
    def test_link_only_login_and_revocation(self):
        denied = self.login_customer("member")
        self.assertContains(denied, "mesmo Discord vinculado")
        self.assertNotIn("lgz_discord_customer", self.client.session)
        customer = DiscordCustomer.objects.get(discord_id=PROFILE["discord_id"])
        link = MinecraftLink.objects.create(customer=customer,
            player_uuid=UUID("b7205730-45d4-4d96-a2f8-813791497ea8"),
            player_name="JogadorTeste", verified_at=timezone.now())
        allowed = self.login_customer("member")
        self.assertContains(allowed, "JogadorTeste")
        self.assertNotContains(allowed, "Ver vínculo")
        self.assertEqual(self.client.session["lgz_discord_customer"], customer.pk)
        self.assertEqual(self.client.get(reverse("customer:minecraft")).status_code, 404)
        self.assertEqual(self.client.post(reverse("customer:minecraft_issue")).status_code, 404)
        link.delete()
        MinecraftLink.objects.create(customer=customer,
            player_uuid=UUID("1f2f49c7-24f0-4bea-8466-e5b580b8566d"),
            player_name="JogadorNovo", verified_at=timezone.now())
        purchases = self.client.get(reverse("customer:orders"), follow=True)
        self.assertContains(purchases, "Entrar com Discord")
        self.assertNotIn("lgz_discord_customer", self.client.session)

    def test_member_has_separate_identity_and_no_tokens(self):
        result=self.login_customer("member")
        self.assertContains(result,"Membro confirmado")
        self.assertNotIn("_auth_user_id",self.client.session)
        self.assertEqual(DiscordCustomer.objects.get().discord_id,PROFILE["discord_id"])
        self.assertEqual(get_user_model().objects.count(),0)
        self.assertEqual(self.client.get(reverse("team_panel:dashboard")).status_code,302)
        self.assertIn("no-store",result.headers["Cache-Control"])
        self.assertEqual(result.headers["Referrer-Policy"],"same-origin")

    def test_outside_receives_invite_and_pending_is_distinct(self):
        outside=self.login_customer("outside")
        self.assertContains(outside,"Você ainda não é membro")
        self.assertContains(outside,CONFIG.invite_url)
        pending=self.login_customer("pending")
        self.assertContains(pending,"Entrada pendente")
        self.assertEqual(DiscordCustomer.objects.count(),1)

    def test_membership_failure_is_not_nonmembership(self):
        state=self.start()
        with patch("customers.provider.exchange_code",return_value="temporary"),patch("customers.provider.current_user",return_value=PROFILE),patch("customers.provider.membership",side_effect=provider.DiscordError(429)):
            result=self.client.get(reverse("customer:callback"),{"state":state,"iss":provider.ISSUER,"code":"temp-code"},follow=True)
        self.assertContains(result,"Participação não confirmada")
        self.assertNotContains(result,"Você ainda não é membro")
        self.assertEqual(DiscordCustomer.objects.get().membership,"unknown")

    def test_state_expiry_mismatch_issuer_and_one_use(self):
        endpoint=reverse("customer:callback")
        state=self.start()
        with patch("customers.provider.exchange_code") as exchange:
            self.client.get(endpoint,{"state":"wrong","iss":provider.ISSUER,"code":"no"})
            self.client.get(endpoint,{"state":state,"iss":"https://other.example","code":"no"})
            self.client.get(endpoint,{"state":state,"iss":provider.ISSUER,"code":"replayed"})
            old=self.start()
            with patch("customers.views.time.time",return_value=0):
                self.client.get(endpoint,{"state":old,"iss":provider.ISSUER,"code":"expired"})
            exchange.assert_not_called()
        self.assertFalse(DiscordCustomer.objects.exists())

    def test_customer_sign_out_keeps_team_session(self):
        admin=get_user_model().objects.create_superuser(username="local-admin")
        self.client.force_login(admin)
        self.login_customer("member")
        self.assertEqual(self.client.get(reverse("customer:logout")).status_code,405)
        self.assertEqual(self.client.post(reverse("customer:logout")).status_code,302)
        session=self.client.session
        self.assertNotIn("lgz_discord_customer",session)
        self.assertEqual(session["_auth_user_id"],str(admin.pk))
        self.assertEqual(self.client.get(reverse("admin:index")).status_code,200)

    def test_start_requires_post_csrf_and_canonical_host(self):
        start=reverse("customer:start")
        self.assertEqual(self.client.get(start).status_code,405)
        self.assertEqual(Client(enforce_csrf_checks=True, HTTP_HOST=HOST).post(start).status_code,403)
        other=Client(HTTP_HOST="localhost:8077")
        self.assertRedirects(other.post(start),reverse("customer:home"))
        self.assertNotIn("lgz_discord_oauth",other.session)

    def test_stale_membership_and_disabled_config(self):
        self.login_customer("member")
        DiscordCustomer.objects.update(checked_at=timezone.now()-timedelta(minutes=16))
        stale=self.client.get(reverse("customer:home"))
        self.assertContains(stale,"Verificação precisa ser atualizada")
        self.assertNotContains(stale,"Membro confirmado")
        self.config.return_value=None
        self.client.post(reverse("customer:logout"))
        self.assertContains(self.client.get(reverse("customer:home")),"Login ainda não configurado")

class ProviderTests(SimpleTestCase):
    def test_discord_member_error_codes(self):
        with patch("customers.provider._request",side_effect=provider.DiscordError(404,10007)):
            self.assertEqual(provider.membership("t",CONFIG.guild_id),"outside")
        for error in (provider.DiscordError(404,10004),provider.DiscordError(403),provider.DiscordError(429)):
            with patch("customers.provider._request",side_effect=error):
                with self.assertRaises(provider.DiscordError):
                    provider.membership("t",CONFIG.guild_id)
        with patch("customers.provider._request",return_value={"joined_at":"2026-12-15T00:00:00+00:00","roles":[],"pending":True}):
            self.assertEqual(provider.membership("t",CONFIG.guild_id),"pending")

    def test_configuration_only_allows_valid_redirects_and_invites(self):
        raw={"CLIENT_ID":CONFIG.client_id,"CLIENT_SECRET":CONFIG.client_secret,"GUILD_ID":CONFIG.guild_id,"REDIRECT_URI":CONFIG.redirect_uri,"INVITE_URL":CONFIG.invite_url}
        self.assertEqual(build_config(raw,allow_loopback=True).redirect_uri,DISCORD_LOCAL_CALLBACK)
        with self.assertRaises(ValueError):
            build_config(raw,allow_loopback=False)
        for url in ["http://evil.example/conta/discord/retorno/","http://127.0.0.1:8077/conta/discord/retorno/?next=x","https://u:p@example.org/conta/discord/retorno/"]:
            with self.assertRaises(ValueError):
                build_config(raw | {"REDIRECT_URI":url},allow_loopback=True)
        self.assertEqual(valid_invite("https://discord.gg.evil.example/legz"),"")

    def test_loopback_pkce_no_secret_only_for_local_mode(self):
        raw={"CLIENT_ID":CONFIG.client_id,"CLIENT_SECRET":"","GUILD_ID":CONFIG.guild_id,
             "REDIRECT_URI":DISCORD_LOCAL_CALLBACK,"INVITE_URL":"","LOCAL_PKCE_ONLY":"1"}
        config=build_config(raw,allow_loopback=True)
        with patch("customers.provider._request",return_value={"access_token":"synthetic-link-test-token","scope":"identify guilds.members.read","token_type":"Bearer"}) as req:
            self.assertEqual(provider.exchange_code(config,"some-code","verifier"),"synthetic-link-test-token")
        self.assertEqual(req.call_args.kwargs["fields"]["client_id"],CONFIG.client_id)
        self.assertEqual(req.call_args.kwargs["fields"]["code_verifier"],"verifier")
        self.assertNotIn("authorization",req.call_args.kwargs)
        with self.assertRaises(ValueError): build_config(raw,allow_loopback=False)
        with self.assertRaises(ValueError): build_config(raw | {"REDIRECT_URI":"https://loja.example.org/conta/discord/retorno/"},allow_loopback=True)
