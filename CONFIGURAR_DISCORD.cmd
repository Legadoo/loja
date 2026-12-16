@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Rode INICIAR_LOJA.cmd uma vez antes de configurar o Discord.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" manage.py configurar_discord
if errorlevel 1 (
  pause
  exit /b 1
)
pause
