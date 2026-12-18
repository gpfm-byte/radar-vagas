@echo off
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\radar-vagas-servidor.lnk" 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\radar-vagas-servidor.vbs" 2>nul
echo Inicio automatico removido. O painel que ja esta rodando para quando voce reiniciar o Windows
echo (ou encerre "pythonw.exe" no Gerenciador de Tarefas).
pause
