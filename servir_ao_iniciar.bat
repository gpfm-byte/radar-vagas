@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (echo Rode instalar.bat primeiro. & pause & exit /b 1)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=(Get-Location).Path; $l=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\radar-vagas-servidor.lnk'); $l.TargetPath=Join-Path $p '.venv\Scripts\pythonw.exe'; $l.Arguments='-m radar_vagas servir'; $l.WorkingDirectory=$p; $l.Save()" || goto erro
start "" ".venv\Scripts\pythonw.exe" -m radar_vagas servir
echo O painel agora liga sozinho quando voce entra no Windows (e ja foi ligado agora).
echo Abra http://localhost:8765 . Para o link com senha do celular, rode servir.bat uma vez.
echo Para desfazer: parar_inicio_automatico.bat
pause
exit /b 0
:erro
echo Nao consegui criar o atalho de inicializacao.
pause
exit /b 1
