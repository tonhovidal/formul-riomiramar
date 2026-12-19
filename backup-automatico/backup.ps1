# Baixa o backup de cada unidade e salva na pasta configurada.
# Roda sozinho pelo Agendador de Tarefas do Windows (veja instalar.bat),
# mas também pode ser rodado na mão: clique com o botão direito > Executar com o PowerShell.

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$aqui = $PSScriptRoot
. (Join-Path $aqui "configuracao.ps1")

New-Item -ItemType Directory -Force -Path $Destino | Out-Null
$log = Join-Path $Destino "backup-log.txt"

function Anotar($texto) {
    $linha = "{0}  {1}" -f (Get-Date -Format "dd/MM/yyyy HH:mm"), $texto
    Write-Host $linha
    Add-Content -Path $log -Value $linha -Encoding UTF8
}

$falhas = 0
foreach ($u in $Unidades) {
    try {
        if ($u.Senha -like "COLOQUE*" -or $u.Endereco -like "*COLOQUE*") {
            throw "falta preencher o endereço ou a senha em configuracao.ps1"
        }
        $url = $u.Endereco.TrimEnd("/")
        $sessao = New-Object Microsoft.PowerShell.Commands.WebRequestSession

        # entra como administrador
        $corpo = @{ nome = "Backup automático"; senha = $u.Senha } | ConvertTo-Json
        $resp = Invoke-RestMethod -Uri "$url/api/entrar" -Method Post -WebSession $sessao `
            -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($corpo))
        if (-not $resp.admin) { throw "a senha está certa, mas não é a de administrador" }

        # baixa o backup
        $pasta = Join-Path $Destino $u.Nome
        New-Item -ItemType Directory -Force -Path $pasta | Out-Null
        $arquivo = Join-Path $pasta ("backup-{0}-{1}.json" -f $u.Nome.ToLower(), (Get-Date -Format "yyyy-MM-dd_HHmm"))
        Invoke-WebRequest -Uri "$url/api/backup" -WebSession $sessao -OutFile $arquivo -UseBasicParsing

        # confere se o arquivo é mesmo um backup
        $conteudo = Get-Content -Path $arquivo -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($conteudo.sistema -ne "reservas-miramar") {
            Remove-Item $arquivo
            throw "o arquivo baixado não é um backup"
        }

        try {
            Invoke-RestMethod -Uri "$url/api/sair" -Method Post -WebSession $sessao `
                -ContentType "application/json" -Body "{}" | Out-Null
        } catch { }

        Anotar ("OK   {0}: {1} reservas -> {2}" -f $u.Nome, @($conteudo.reservas).Count, $arquivo)
    }
    catch {
        $falhas++
        Anotar ("ERRO {0}: {1}" -f $u.Nome, $_.Exception.Message)
    }
}

if ($falhas -gt 0) { exit 1 }
