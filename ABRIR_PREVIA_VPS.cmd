@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "preparar_previa_vps.py" (
  echo Extraia o ZIP inteiro em uma pasta nova antes de abrir este arquivo.
  goto falha
)
where py.exe >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; sys.exit(not ((3,10) <= sys.version_info[:2]))" >nul 2>&1
  if not errorlevel 1 goto pylauncher
)
where python.exe >nul 2>&1
if not errorlevel 1 (
  python -c "import sys; sys.exit(not ((3,10) <= sys.version_info[:2]))" >nul 2>&1
  if not errorlevel 1 goto pythonpath
)
echo Falta Python 3.10 ou mais recente no PATH. Nao foi feito nenhum ajuste no servidor.
goto falha

:pylauncher
py -3 -B preparar_previa_vps.py %*
goto fim

:pythonpath
python -B preparar_previa_vps.py %*
goto fim

:fim
if errorlevel 1 goto falha
exit /b 0

:falha
echo.
echo A previa nao foi iniciada. Confira a mensagem acima.
pause
exit /b 1
