@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto falha
)
".venv\Scripts\python.exe" -c "import django, PIL" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto falha
)
".venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 goto falha
if not exist ".demo-seeded" (
  ".venv\Scripts\python.exe" manage.py seed_demo
  if errorlevel 1 goto falha
  type nul > ".demo-seeded"
)
echo.
echo Loja: http://127.0.0.1:8077/
echo Minha conta: http://127.0.0.1:8077/conta/
echo Painel da equipe: http://127.0.0.1:8077/painel/
echo Admin Django (superadmin): http://127.0.0.1:8077/admin/
echo Use Ctrl+C para encerrar o servidor.
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8077 --noreload
if errorlevel 1 goto falha
goto :eof
:falha
echo.
echo A loja nao conseguiu iniciar. Confira a mensagem acima.
pause
exit /b 1
