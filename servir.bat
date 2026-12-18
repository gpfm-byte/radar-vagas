@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
echo Na primeira vez o Windows pergunta sobre o firewall: permita em "Redes privadas".
.venv\Scripts\python -m radar_vagas servir
pause
