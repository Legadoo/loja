import os

from django.core.management.base import BaseCommand, CommandError

from config.publication import discord_checks, publication_checks


class Command(BaseCommand):
    help = "Valida a configuração planejada da vitrine sem conectar, publicar ou exibir segredos."

    def handle(self, *args, **options):
        for message in discord_checks(os.environ):
            self.stdout.write(self.style.WARNING(message))
        problems = publication_checks(os.environ)
        if problems:
            for message in problems:
                self.stdout.write(f"- {message}")
            raise CommandError("A configuração atual não está pronta para publicação.")
        self.stdout.write(self.style.SUCCESS("Configuração da vitrine passou na pré-checagem."))
        self.stdout.write("Ainda verifique conexão ao banco, HTTPS, arquivos estáticos e login no servidor alvo.")
        self.stdout.write("Checkout e entrega continuam desligados.")
