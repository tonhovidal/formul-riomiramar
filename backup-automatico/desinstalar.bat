@echo off
rem Remove o backup automatico (os arquivos de backup ja baixados continuam na pasta).
powershell.exe -NoProfile -Command "Unregister-ScheduledTask -TaskName 'Backup Reservas Miramar' -Confirm:$false"
echo Backup automatico removido.
pause
