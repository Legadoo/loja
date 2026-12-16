import getpass
import json
import os
import sys
import tempfile
import warnings
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from customers.discord_config import DISCORD_LOCAL_CALLBACK,build_config,local_config_path

class Command(BaseCommand):
    help="Configura OAuth2 do Discord localmente, sem colocar o segredo na pasta do projeto."

    def handle(self,*args,**options):
        if not settings.DEBUG or not sys.stdin.isatty():
            raise CommandError("Use o assistente em uma janela local de terminal interativa.")
        path=local_config_path()
        if path is None:
            raise CommandError("LOCALAPPDATA indisponível. Use as variáveis de ambiente DISCORD_*.")
        if path.exists() and input("Já existe uma configuração local. Deseja substituir? [s/N]: ").strip().lower() not in ("s","sim"):
            self.stdout.write("Configuração mantida.")
            return
        self.stdout.write("Cadastre esta URL em OAuth2 > Redirects no Discord Developer Portal:")
        self.stdout.write(DISCORD_LOCAL_CALLBACK)
        try:
            application=input("Client ID do aplicativo: ").strip()
            guild=input("ID do servidor Discord: ").strip()
            invite=input("Convite oficial completo (opcional): ").strip()
            with warnings.catch_warnings():
                warnings.simplefilter("error",getpass.GetPassWarning)
                secret=getpass.getpass("Client Secret (Enter para o teste local sem segredo): ").strip()
        except (EOFError,KeyboardInterrupt,getpass.GetPassWarning):
            raise CommandError("Configuração cancelada ou entrada protegida indisponível.") from None
        data={"CLIENT_ID":application,"CLIENT_SECRET":secret,"GUILD_ID":guild,"REDIRECT_URI":DISCORD_LOCAL_CALLBACK,"INVITE_URL":invite}
        if not secret:
            data["LOCAL_PKCE_ONLY"]="1"
        try:
            build_config(data,allow_loopback=True)
        except ValueError as err:
            raise CommandError(str(err)) from None
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as out:
                temp=out.name
                json.dump(data,out)
            os.replace(temp,path)
            temp=None
        finally:
            if temp:
                os.unlink(temp)
        self.stdout.write(self.style.SUCCESS("Configuração salva fora do projeto. Abra http://127.0.0.1:8077/conta/ no computador. O login real precisa ser testado no Discord."))
