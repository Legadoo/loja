@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Rode INICIAR_LOJA.cmd uma vez antes de criar o administrador.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" manage.py createsuperuser
pause
