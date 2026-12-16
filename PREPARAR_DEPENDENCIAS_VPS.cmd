@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist manage.py goto fail
if exist ".venv\Scripts\python.exe" goto install
where py.exe >nul 2>&1
if errorlevel 1 goto fallback
py -3.13 -m venv .venv
if not errorlevel 1 goto install
:fallback
where python.exe >nul 2>&1
if errorlevel 1 goto missing
python -c "import sys; sys.exit(not ((3,10) <= sys.version_info[:2]))"
if errorlevel 1 goto missing
python -m venv .venv
if errorlevel 1 goto fail
:install
".venv\Scripts\python.exe" -m pip --require-virtualenv --disable-pip-version-check install -r requirements-vps.txt
if errorlevel 1 goto fail
echo Dependencias prontas na pasta da Legendaryz. Banco, Caddy e sites existentes nao foram alterados.
exit /b 0
:missing
echo Instale o Python 3.13 x64 pelo site oficial e abra um novo terminal.
:fail
exit /b 1
