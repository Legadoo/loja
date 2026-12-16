import io
import os
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .publication import discord_checks, publication_checks

GOOD = {"DJANGO_DEBUG":"0", "DJANGO_SECRET_KEY":"abcXYZ0123456789-ABCDEFxyzPQRSTUvwxZABCDEFGHIJKLMNOP",
        "DJANGO_PUBLIC_HOST":"loja.example.com", "PGHOST":"db.example.com",
        "PGDATABASE":"db_teste", "PGUSER":"role_ficticio", "PGPASSWORD":"valor_ficticio"}


class PublicationTests(SimpleTestCase):
    def test_accepts_valid_public_configuration_without_checkout(self):
        self.assertEqual(publication_checks(GOOD), [])
        self.assertTrue(discord_checks(GOOD))
        output = io.StringIO()
        with patch.dict(os.environ, GOOD, clear=True):
            call_command("verificar_publicacao", stdout=output)
        self.assertIn("Checkout e entrega continuam desligados", output.getvalue())

    def test_refuses_unsafe_prelaunch_options(self):
        for key,value in (("DJANGO_DEBUG","1"), ("DJANGO_PUBLIC_HOST","*"), ("DJANGO_PUBLIC_HOST","loja.local"),
                          ("DJANGO_PUBLIC_HOST","https://loja.example.com"), ("PGHOST",""), ("PGPORT","99999"),
                          ("PGSSLMODE","disable"), ("LGZ_MP_LIVE_ENABLED","1"), ("MINECRAFT_LINK_KEY","segredo"),
                          ("LGZ_MP_ORDERS_TEST_ENABLED","1"), ("LGZ_MP_TEST_ACCESS_TOKEN","segredo")):
            with self.subTest(key=key, value=value):
                self.assertTrue(publication_checks(GOOD | {key:value}))

    def test_discord_callback_requires_exact_matching_domain(self):
        e=GOOD | {"DISCORD_CLIENT_ID":"100000000000000001", "DISCORD_GUILD_ID":"100000000000000002",
                  "DISCORD_CLIENT_SECRET":"a"*36, "DISCORD_REDIRECT_URI":"https://loja.example.com/conta/discord/retorno/"}
        self.assertEqual(discord_checks(e), [])
        self.assertTrue(discord_checks(e | {"DISCORD_REDIRECT_URI":"http://127.0.0.1:8077/conta/discord/retorno/"}))

    def test_precheck_never_prints_secret(self):
        out=io.StringIO()
        with patch.dict(os.environ, GOOD | {"LGZ_MP_LIVE_ACCESS_TOKEN":"segredo-nao-exibir"},clear=True):
            with self.assertRaises(CommandError):
                call_command("verificar_publicacao", stdout=out)
        self.assertIn("LGZ_MP_LIVE_ACCESS_TOKEN",out.getvalue())
        self.assertNotIn("segredo-nao-exibir",out.getvalue())
