# ============================================================
#  Configuração do backup automático das reservas Miramar
#  Edite só o que está entre aspas. Salve e feche.
# ============================================================

# Pasta do seu computador onde os backups vão ficar.
# Cada unidade ganha uma subpasta dentro dela.
$Destino = "C:\Backups Miramar"

# Endereço de cada sistema e a senha de ADMINISTRADOR dele
# (a mesma da variável MIRAMAR_SENHA_ADMIN no Railway).
$Unidades = @(
    @{
        Nome     = "Restaurante"
        Endereco = "https://miramareservas.up.railway.app"
        Senha    = "COLOQUE-A-SENHA-DE-ADMIN-AQUI"
    },
    @{
        Nome     = "Genipabu"
        Endereco = "https://COLOQUE-O-ENDERECO-DO-GENIPABU.up.railway.app"
        Senha    = "COLOQUE-A-SENHA-DE-ADMIN-AQUI"
    }
)

# De quantos em quantos dias o backup roda.
$IntervaloDias = 3
