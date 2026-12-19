# Cria a tarefa no Agendador de Tarefas do Windows que roda o backup.
# Use o instalar.bat (ele chama este arquivo).

$ErrorActionPreference = "Stop"
$aqui = $PSScriptRoot
. (Join-Path $aqui "configuracao.ps1")

$script = Join-Path $aqui "backup.ps1"
$nomeTarefa = "Backup Reservas Miramar"

$acao = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
# todo dia às 12h, de $IntervaloDias em $IntervaloDias dias
$quando = New-ScheduledTaskTrigger -Daily -DaysInterval $IntervaloDias -At "12:00"
# se o PC estiver desligado na hora, roda assim que ligar; espera ter internet
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $nomeTarefa -Action $acao -Trigger $quando -Settings $ajustes `
    -Description "Baixa o backup das reservas Miramar para $Destino" -Force | Out-Null

Write-Host ""
Write-Host "Tarefa '$nomeTarefa' criada: roda a cada $IntervaloDias dias, as 12h."
Write-Host "Fazendo o primeiro backup agora para testar..."
Write-Host ""
& $script
Write-Host ""
if ($LASTEXITCODE -eq 0) {
    Write-Host "Tudo certo! Os backups estao em: $Destino"
} else {
    Write-Host "Algo deu errado. Veja a mensagem acima e confira o configuracao.ps1."
}
