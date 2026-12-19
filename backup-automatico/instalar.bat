@echo off
rem Instala o backup automatico das reservas Miramar (de 3 em 3 dias).
rem Antes, preencha o arquivo configuracao.ps1.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
echo.
pause
