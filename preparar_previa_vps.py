"""Prepare an isolated, loopback-only Legendaryz preview. Never deploys a service."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
MARKER = ROOT / ".legendaryz-previa-vps"
DATABASE = ROOT / "db.sqlite3"
FIXTURE = ROOT / "catalogo-inicial.json"


def env_for_shop():
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("DJANGO_", "PG", "LGZ_", "DISCORD_", "MINECRAFT_", "PYTHON"))
           and k.upper() not in {"DATABASE_URL", "LOCALAPPDATA", "VIRTUAL_ENV"}}
    env.update(DJANGO_DEBUG="1", DJANGO_ALLOWED_HOSTS="127.0.0.1",
               PIP_REQUIRE_VIRTUALENV="1", PYTHONUNBUFFERED="1")
    return env


def checked(args, env):
    subprocess.run(args, cwd=ROOT, env=env, check=True)


def prepare(env):
    if not (ROOT / "manage.py").is_file() or not FIXTURE.is_file():
        raise RuntimeError("Extraia todo o ZIP em uma pasta nova.")
    executable = ROOT / ".venv" / "Scripts" / "python.exe"
    if DATABASE.exists() and not MARKER.is_file():
        raise RuntimeError("Esta pasta ja tem um banco que nao pertence a esta previa. Extraia em outra pasta.")
    if not executable.is_file():
        print("Montando o ambiente exclusivo da Legendaryz...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    python = str(executable)
    probe = subprocess.run([python, "-B", "-c", "import django, PIL"], cwd=ROOT, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode:
        print("Instalando dependencias somente na pasta da Legendaryz...", flush=True)
        checked([python, "-m", "pip", "--disable-pip-version-check", "install", "-r", "requirements.txt"], env)
    if not MARKER.exists():
        with MARKER.open("x", encoding="ascii") as f:
            f.write("legendaryz-vps-preview-v1\n")
    if MARKER.read_text(encoding="ascii").strip() != "legendaryz-vps-preview-v1":
        raise RuntimeError("Pasta de previa desconhecida. Nenhum banco foi alterado.")
    checked([python, "-B", "manage.py", "migrate", "--noinput"], env)
    # Never overwrite edits or pre-existing products.
    load_if_empty = ("from shop.models import Product; from django.core.management import call_command; "
                     "call_command('loaddata','catalogo-inicial.json') if not Product.objects.exists() else None")
    checked([python, "-B", "manage.py", "shell", "-c", load_if_empty], env)
    checked([python, "-B", "manage.py", "check"], env)
    return python


def port_for_preview():
    for port in range(8078, 8091):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    raise RuntimeError("Nenhuma porta local livre entre 8078 e 8090. Nenhum servico existente foi alterado.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--somente-preparar", action="store_true")
    options = parser.parse_args()
    env = env_for_shop()
    python = prepare(env)
    if options.somente_preparar:
        print("PREVIA PREPARADA. Nenhuma porta foi aberta.", flush=True)
        return 0
    port = port_for_preview()
    print(f"Na propria VPS, abra http://127.0.0.1:{port}/", flush=True)
    print("Apenas previa local. Sem cobranca, entrega, firewall, proxy ou alteracao de outro site.", flush=True)
    print("Deixe esta janela aberta. Ctrl+C encerra somente esta previa.", flush=True)
    subprocess.run([python, "-B", "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"], cwd=ROOT,
                   env=env, check=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nPrevia encerrada.")
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Nao foi possivel preparar a previa: {exc}")
