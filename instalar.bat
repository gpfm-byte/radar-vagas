@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
echo Criando o ambiente Python...
%PY% -m venv .venv || goto erro
.venv\Scripts\python -m pip install --upgrade pip >nul
.venv\Scripts\python -m pip install -r requirements.txt || goto erro
if not exist links.txt copy links.exemplo.txt links.txt >nul
echo.
echo Pronto. Coloque seu curriculo na pasta curriculos e rode analisar.bat
pause
exit /b 0
:erro
echo.
echo Falhou. Instale o Python 3.11 ou mais novo em python.org (marque "Add python.exe to PATH") e rode de novo.
pause
exit /b 1
