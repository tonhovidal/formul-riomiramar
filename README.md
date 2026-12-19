# Reservas — Restaurante Miramar

Sistema simples de reservas para a equipe do Miramar. Abre no navegador
(computador, tablet ou celular) e guarda tudo num arquivo só, `reservas.db`.

## O que ele faz

- **Nova reserva**: cliente, data, quantidade de pessoas, telefone,
  preferência de local (campo livre de anotação) e se a jacuzzi está incluída.
  Nenhum campo pode ficar em branco.
- **Quem registrou**: quem abre o sistema coloca o próprio nome. Toda reserva
  mostra quem registrou e quando. Se alguém alterar depois, aparece também.
- **Lista com filtros**: por data (hoje, amanhã, fim de semana, próximos 7
  dias, este mês ou um período de/até), por nome ou telefone do cliente,
  com ou sem jacuzzi e por quem registrou. A lista vem separada por dia, com
  o total de reservas e de pessoas.
- Editar e apagar reservas, botão de WhatsApp para falar com o cliente
  e lista pronta para imprimir (Ctrl+P).

## Como usar

Precisa só do [Python 3](https://www.python.org/downloads/) (versão 3.9 ou mais nova).
Não tem nada para instalar além disso.

```bash
python3 servidor.py
```

No Windows, pode ser `python servidor.py`.

Depois é só abrir **http://localhost:8000** no navegador.

Para usar em outros aparelhos na mesma rede Wi-Fi, abra
`http://IP-DO-COMPUTADOR:8000` (o IP aparece em Configurações de rede do
computador onde o sistema está rodando).

### Senha da equipe (recomendado)

Sem senha, qualquer um na rede consegue entrar só digitando um nome. Para pedir
uma senha na entrada:

```bash
MIRAMAR_SENHA=suasenha python3 servidor.py
```

No Windows (PowerShell):

```powershell
$env:MIRAMAR_SENHA="suasenha"; python servidor.py
```

Outras opções:

- `MIRAMAR_SENHA_ADMIN`: senha do administrador. Quem entra com ela vê a aba **Histórico**, com tudo o que foi feito no sistema (quem entrou, criou, alterou ou apagou reservas, quando, de qual aparelho e com os dados completos da reserva apagada). Sem essa variável, ninguém vê o histórico, mas ele continua sendo gravado.
- `MIRAMAR_UNIDADE`: nome da unidade que aparece na tela (ex.: `Genipabu` mostra "Miramar Genipabu").
- `MIRAMAR_LOGO`: arquivo da logo dentro da pasta `static/` (ex.: `logo-genipabu.png`). Sem ela, usa `logo.png`.
- `MIRAMAR_PORTA`: troca a porta (padrão 8000).

## Mais de uma unidade

Cada unidade roda como um serviço separado, com o mesmo código, mas com
disco, senha e endereço próprios. As reservas de uma unidade nunca aparecem
na outra. No Railway, repita os passos abaixo num serviço novo e acrescente
a variável `MIRAMAR_UNIDADE` com o nome da unidade.

## Colocar na internet (Railway)

Para a equipe acessar de qualquer lugar:

1. Crie uma conta em https://railway.com entrando com o GitHub.
2. **New Project → Deploy from GitHub repo** e escolha `formul-riomiramar`.
3. No serviço criado, em **Variables**, adicione:
   - `MIRAMAR_SENHA` = a senha da equipe
   - `MIRAMAR_BANCO` = `/data/reservas.db`
4. Clique com o botão direito no serviço → **Attach Volume** e use `/data` como caminho.
   Sem isso, as reservas se perdem toda vez que o sistema reinicia.
5. Em **Settings → Networking → Generate Domain**. O endereço gerado é o que a equipe vai usar.

O sistema já lê a porta que o Railway define (`PORT`), então não precisa de mais nada.

## Backup

Quem entra com a senha de administrador (`MIRAMAR_SENHA_ADMIN`) vê a aba **Backup**:

- **Baixar backup**: um arquivo `.json` com todas as reservas e o histórico.
  Guarde num lugar seguro (Google Drive, pendrive, e-mail). Recomendado: uma vez por semana.
- **Baixar planilha (Excel)**: as reservas num `.csv` que abre no Excel, só para consulta.
- **Restaurar**: escolha um arquivo de backup. As reservas que faltam são adicionadas;
  nada do que já existe é apagado ou alterado. Pode restaurar o mesmo arquivo duas
  vezes sem duplicar nada.

A aba mostra quando foi o último backup e fica em vermelho se passou de 7 dias.
Cada backup baixado ou restaurado também aparece no Histórico.

### Backup automático no seu computador (Windows)

A pasta `backup-automatico/` tem um programinha que o Windows roda sozinho
de 3 em 3 dias: ele entra em cada unidade com a senha de administrador e
salva o backup numa pasta do seu PC.

1. Abra `configuracao.ps1` no Bloco de Notas, preencha a pasta de destino,
   o endereço e a senha de administrador de cada unidade e salve.
2. Dê dois cliques em `instalar.bat`. Ele cria a tarefa e já faz o primeiro backup.
3. Os arquivos ficam em `C:\Backups Miramar\<unidade>\` e o resultado de cada
   rodada vai para `backup-log.txt`, na mesma pasta.

Se o PC estiver desligado na hora marcada, o backup roda assim que ele ligar.
Para parar, use `desinstalar.bat`.

Rodando no próprio computador, as reservas ficam no arquivo `reservas.db`, na pasta do sistema.
