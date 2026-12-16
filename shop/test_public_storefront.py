import os
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, Client, override_settings
from django.urls import reverse

from customers.models import CustomerOrder, DiscordCustomer
from . import discord_community as dc

GUILD = dc.DEFAULT_GUILD


class DiscordCommunityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_widget_uses_aggregate_only(self):
        raw={"id":GUILD,"presence_count":27,"members":[{"username":"hidden-name"}],"channels":[{"name":"hidden-channel"}]}
        with patch.object(dc,"get_config",return_value=None), patch.object(dc,"invite_url",return_value=""), patch.object(dc,"_read",return_value=raw) as read:
            response = self.client.get(reverse("discord_status"))
            self.assertEqual(response.json(), {"online":27,"members":None,"invite":""})
            self.assertNotContains(response,"hidden-name")
            self.client.get(reverse("discord_status"))
            read.assert_called_once_with("/guilds/"+GUILD+"/widget.json")

    def test_valid_invite_enables_total_and_online_fallback(self):
        link = "https://discord.gg/ExampleCode"
        result = {"guild":{"id":GUILD},"approximate_presence_count":0,"approximate_member_count":214}
        with patch.object(dc,"get_config",return_value=None), patch.object(dc,"invite_url",return_value=link), patch.object(dc,"_read",side_effect=[{}, result]):
            self.assertEqual(dc.community(),{"online":0,"members":214,"invite":link})

    def test_wrong_guild_or_unavailable_never_supplies_counts_or_links(self):
        link = "https://discord.gg/ExampleCode"
        other = {"guild":{"id":"100000000000000001"},"approximate_presence_count":30000,"approximate_member_count":80000}
        with patch.object(dc,"get_config",return_value=None), patch.object(dc,"invite_url",return_value=link), patch.object(dc,"_read",side_effect=[{}, other]):
            self.assertEqual(dc.community(),{"online":None,"members":None,"invite":""})

    def test_page_follows_pdf_structure_without_mock_counts(self):
        response = self.client.get(reverse("discord"))
        for text in ("Entre para a comunidade.", "Online agora", "# anúncios", "# eventos", "# comunidade", "Abrir no Discord"):
            self.assertContains(response, text)
        self.assertNotContains(response, "18.420")
        self.assertNotContains(response, "2.841")


@override_settings(DEBUG=True)
class OfficialStorefrontTests(TestCase):
    def test_public_pages_and_purchase_history_exclude_test_mode(self):
        flags = {"LGZ_STORE_LOCAL_SIMULATOR":"0","LGZ_MP_TEST_ENABLED":"0","LGZ_MP_ORDERS_TEST_ENABLED":"0"}
        client=Client(HTTP_HOST="127.0.0.1:8077")
        buyer=DiscordCustomer.objects.create(discord_id="100000000000000555", username="buyer")
        sample=CustomerOrder.objects.create(customer=buyer, amount=10, checkout_backend="mp_test")
        session=client.session
        session["lgz_discord_customer"]=buyer.pk
        session.save()
        with patch.dict(os.environ,flags):
            for name in ("home","catalog","support","cash","discord"):
                with self.subTest(name=name):
                    r=client.get(reverse(name))
                    self.assertNotContains(r,"Vitrine de demonstração")
                    self.assertNotContains(r,"Revisar pedido de teste")
            self.assertEqual(client.get(reverse("checkout_review")).status_code,404)
            self.assertNotContains(client.get(reverse("customer:orders")),sample.short_reference)
            self.assertEqual(client.get(reverse("customer:order_detail",args=[sample.reference])).status_code,404)
