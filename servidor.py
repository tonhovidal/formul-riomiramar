"""
Reservas do Restaurante Miramar.

Servidor pequeno, só com a biblioteca padrão do Python (3.9 ou mais novo).
Os dados ficam no arquivo reservas.db, ao lado deste script.

Para rodar:
    python3 servidor.py

Variáveis opcionais:
    MIRAMAR_SENHA   senha da equipe (sem ela, basta informar o nome para entrar)
    MIRAMAR_SENHA_ADMIN  senha do administrador: quem entra com ela vê o histórico
    MIRAMAR_UNIDADE nome da unidade mostrado na tela (ex.: Genipabu)
    MIRAMAR_LOGO    arquivo da logo dentro de static/ (padrão logo.png)
    MIRAMAR_PORTA   porta do servidor (padrão: PORT, se existir, ou 8000)
    MIRAMAR_BANCO   caminho do arquivo do banco (padrão: reservas.db nesta pasta)
"""

import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PASTA = Path(__file__).resolve().parent
PASTA_STATIC = PASTA / "static"
BANCO = Path(os.environ.get("MIRAMAR_BANCO", PASTA / "reservas.db"))
SENHA = os.environ.get("MIRAMAR_SENHA", "")
SENHA_ADMIN = os.environ.get("MIRAMAR_SENHA_ADMIN", "")
UNIDADE = os.environ.get("MIRAMAR_UNIDADE", "").strip()
LOGO = os.environ.get("MIRAMAR_LOGO", "logo.png").strip()
PORTA = int(os.environ.get("MIRAMAR_PORTA") or os.environ.get("PORT") or "8000")
COOKIE = "miramar_sessao"

TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
}

trava = threading.Lock()


def conectar():
    con = sqlite3.connect(BANCO)
    con.row_factory = sqlite3.Row
    return con


def preparar_banco():
    with conectar() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS reservas (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente       TEXT    NOT NULL,
                data          TEXT    NOT NULL,
                pessoas       INTEGER NOT NULL,
                local         TEXT    NOT NULL,
                telefone      TEXT    NOT NULL,
                jacuzzi       INTEGER NOT NULL,
                registrado_por TEXT   NOT NULL,
                registrado_em  TEXT   NOT NULL,
                alterado_por   TEXT,
                alterado_em    TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_reservas_data ON reservas (data);

            CREATE TABLE IF NOT EXISTS sessoes (
                token     TEXT PRIMARY KEY,
                nome      TEXT NOT NULL,
                criada_em TEXT NOT NULL
            );

            -- histórico de tudo o que foi feito; só o administrador vê
            CREATE TABLE IF NOT EXISTS historico (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                quando     TEXT NOT NULL,
                quem       TEXT NOT NULL,
                acao       TEXT NOT NULL,
                reserva_id INTEGER,
                antes      TEXT,
                depois     TEXT,
                ip         TEXT,
                aparelho   TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_historico_quando ON historico (quando);
            """
        )
        colunas = [l["name"] for l in con.execute("PRAGMA table_info(sessoes)")]
        if "admin" not in colunas:
            con.execute("ALTER TABLE sessoes ADD COLUMN admin INTEGER NOT NULL DEFAULT 0")


def registrar(con, quem, acao, origem, reserva_id=None, antes=None, depois=None):
    """Grava uma linha no histórico. Os dados da reserva vão inteiros, como estavam."""
    paraj = lambda r: json.dumps(como_dict(r), ensure_ascii=False) if r is not None else None
    con.execute(
        """INSERT INTO historico (quando, quem, acao, reserva_id, antes, depois, ip, aparelho)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (agora(), quem, acao, reserva_id, paraj(antes), paraj(depois), origem[0], origem[1]),
    )


def agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def como_dict(linha):
    r = dict(linha)
    r["jacuzzi"] = bool(r["jacuzzi"])
    return r


def validar(dados):
    """Confere os campos do formulário. Devolve (reserva, erros)."""
    erros = {}

    cliente = str(dados.get("cliente", "")).strip()
    if not cliente:
        erros["cliente"] = "Informe o nome do cliente."

    data_txt = str(dados.get("data", "")).strip()
    try:
        date.fromisoformat(data_txt)
    except ValueError:
        erros["data"] = "Escolha a data da reserva."

    try:
        pessoas = int(dados.get("pessoas"))
        if pessoas < 1 or pessoas > 500:
            raise ValueError
    except (TypeError, ValueError):
        pessoas = 0
        erros["pessoas"] = "Quantas pessoas? (pelo menos 1)"

    local = str(dados.get("local", "")).strip()
    if not local:
        erros["local"] = "Anote a preferência de local (ou \"sem preferência\")."

    telefone = str(dados.get("telefone", "")).strip()
    if len(re.sub(r"\D", "", telefone)) < 8:
        erros["telefone"] = "Telefone incompleto."

    jacuzzi = dados.get("jacuzzi")
    if not isinstance(jacuzzi, bool):
        erros["jacuzzi"] = "Marque se a jacuzzi está incluída."

    reserva = {
        "cliente": cliente,
        "data": data_txt,
        "pessoas": pessoas,
        "local": local,
        "telefone": telefone,
        "jacuzzi": 1 if jacuzzi else 0,
    }
    return reserva, erros


class Handler(BaseHTTPRequestHandler):
    server_version = "Miramar"

    # ---------- utilidades ----------

    def log_message(self, formato, *args):
        print("[%s] %s" % (self.log_date_time_string(), formato % args))

    def responder(self, status, corpo=None, extra=None):
        dados = json.dumps(corpo if corpo is not None else {}, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(dados)

    def ler_json(self):
        if "application/json" not in self.headers.get("Content-Type", ""):
            return None
        tamanho = int(self.headers.get("Content-Length") or 0)
        # a restauração de backup pode mandar arquivos grandes; o resto é pequeno
        limite = 100_000
        if urlparse(self.path).path == "/api/backup/restaurar":
            s = self.sessao()
            if s and s["admin"]:
                limite = 50_000_000
        if tamanho > limite:
            return None
        try:
            return json.loads(self.rfile.read(tamanho) or b"{}")
        except json.JSONDecodeError:
            return None

    def token(self):
        bruto = self.headers.get("Cookie")
        if not bruto:
            return None
        c = cookies.SimpleCookie()
        try:
            c.load(bruto)
        except cookies.CookieError:
            return None
        return c[COOKIE].value if COOKIE in c else None

    def sessao(self):
        tok = self.token()
        if not tok:
            return None
        with conectar() as con:
            return con.execute("SELECT nome, admin FROM sessoes WHERE token = ?", (tok,)).fetchone()

    def usuario(self):
        s = self.sessao()
        return s["nome"] if s else None

    def origem(self):
        """IP e aparelho de quem fez a ação (atrás do Railway, o IP vem no X-Forwarded-For)."""
        ip = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or self.client_address[0]
        return ip, (self.headers.get("User-Agent") or "")[:300]

    def arquivo(self, caminho):
        alvo = (PASTA_STATIC / caminho).resolve()
        if PASTA_STATIC not in alvo.parents or not alvo.is_file():
            self.send_error(404)
            return
        dados = alvo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(alvo.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    # ---------- rotas ----------

    def do_GET(self):
        url = urlparse(self.path)

        if url.path == "/":
            return self.arquivo("index.html")
        if url.path.startswith("/static/"):
            return self.arquivo(url.path[len("/static/"):])

        if url.path == "/api/eu":
            s = self.sessao()
            return self.responder(200, {"nome": s["nome"] if s else None,
                                        "admin": bool(s and s["admin"]),
                                        "pede_senha": bool(SENHA or SENHA_ADMIN), "unidade": UNIDADE,
                                        "logo": f"/static/{LOGO}"})

        if url.path == "/api/historico":
            s = self.sessao()
            if not s or not s["admin"]:
                return self.responder(403, {"erro": "Só o administrador vê o histórico."})
            return self.historico(parse_qs(url.query))

        if url.path in ("/api/backup", "/api/backup/planilha", "/api/backup/info"):
            s = self.sessao()
            if not s or not s["admin"]:
                return self.responder(403, {"erro": "Só o administrador mexe no backup."})
            if url.path == "/api/backup/info":
                return self.backup_info()
            return self.backup_baixar(s["nome"], planilha=url.path.endswith("planilha"))

        if url.path == "/api/reservas":
            if not self.usuario():
                return self.responder(401, {"erro": "Entre com seu nome primeiro."})
            return self.listar(parse_qs(url.query))

        self.send_error(404)

    def do_POST(self):
        caminho = urlparse(self.path).path
        dados = self.ler_json()
        if dados is None:
            return self.responder(400, {"erro": "Requisição inválida."})

        if caminho == "/api/entrar":
            return self.entrar(dados)
        if caminho == "/api/sair":
            return self.sair()

        if caminho == "/api/backup/restaurar":
            s = self.sessao()
            if not s or not s["admin"]:
                return self.responder(403, {"erro": "Só o administrador mexe no backup."})
            return self.backup_restaurar(s["nome"], dados)

        nome = self.usuario()
        if not nome:
            return self.responder(401, {"erro": "Sua sessão expirou. Entre de novo."})

        if caminho == "/api/reservas":
            reserva, erros = validar(dados)
            if erros:
                return self.responder(422, {"erros": erros})
            reserva.update(registrado_por=nome, registrado_em=agora())
            with trava, conectar() as con:
                cur = con.execute(
                    """INSERT INTO reservas
                       (cliente, data, pessoas, local, telefone, jacuzzi, registrado_por, registrado_em)
                       VALUES (:cliente, :data, :pessoas, :local, :telefone, :jacuzzi,
                               :registrado_por, :registrado_em)""",
                    reserva,
                )
                linha = con.execute("SELECT * FROM reservas WHERE id = ?", (cur.lastrowid,)).fetchone()
                registrar(con, nome, "criou", self.origem(), linha["id"], depois=linha)
            return self.responder(201, como_dict(linha))

        self.send_error(404)

    def do_PUT(self):
        m = re.fullmatch(r"/api/reservas/(\d+)", urlparse(self.path).path)
        if not m:
            return self.send_error(404)
        nome = self.usuario()
        if not nome:
            return self.responder(401, {"erro": "Sua sessão expirou. Entre de novo."})
        dados = self.ler_json()
        if dados is None:
            return self.responder(400, {"erro": "Requisição inválida."})

        reserva, erros = validar(dados)
        if erros:
            return self.responder(422, {"erros": erros})
        reserva.update(id=int(m.group(1)), alterado_por=nome, alterado_em=agora())
        with trava, conectar() as con:
            antes = con.execute("SELECT * FROM reservas WHERE id = ?", (reserva["id"],)).fetchone()
            if not antes:
                return self.responder(404, {"erro": "Essa reserva não existe mais."})
            con.execute(
                """UPDATE reservas SET cliente = :cliente, data = :data, pessoas = :pessoas,
                       local = :local, telefone = :telefone, jacuzzi = :jacuzzi,
                       alterado_por = :alterado_por, alterado_em = :alterado_em
                   WHERE id = :id""",
                reserva,
            )
            linha = con.execute("SELECT * FROM reservas WHERE id = ?", (reserva["id"],)).fetchone()
            registrar(con, nome, "alterou", self.origem(), linha["id"], antes=antes, depois=linha)
        return self.responder(200, como_dict(linha))

    def do_DELETE(self):
        m = re.fullmatch(r"/api/reservas/(\d+)", urlparse(self.path).path)
        if not m:
            return self.send_error(404)
        nome = self.usuario()
        if not nome:
            return self.responder(401, {"erro": "Sua sessão expirou. Entre de novo."})
        with trava, conectar() as con:
            linha = con.execute("SELECT * FROM reservas WHERE id = ?", (m.group(1),)).fetchone()
            con.execute("DELETE FROM reservas WHERE id = ?", (m.group(1),))
            if linha:
                registrar(con, nome, "apagou", self.origem(), linha["id"], antes=linha)
        if linha:
            print(f"Reserva {m.group(1)} ({linha['cliente']}, {linha['data']}) apagada por {nome}")
        return self.responder(200, {"ok": True})

    # ---------- ações ----------

    def entrar(self, dados):
        nome = " ".join(str(dados.get("nome", "")).split())[:60]
        if not nome:
            return self.responder(422, {"erro": "Diga seu nome para a gente saber quem registrou."})
        senha = str(dados.get("senha", "")).encode()
        admin = bool(SENHA_ADMIN) and hmac.compare_digest(senha, SENHA_ADMIN.encode())
        if not admin and SENHA and not hmac.compare_digest(senha, SENHA.encode()):
            return self.responder(403, {"erro": "Senha errada."})
        tok = secrets.token_urlsafe(32)
        with trava, conectar() as con:
            con.execute("INSERT INTO sessoes (token, nome, criada_em, admin) VALUES (?, ?, ?, ?)",
                        (tok, nome, agora(), int(admin)))
            registrar(con, nome, "entrou como administrador" if admin else "entrou", self.origem())
        biscoito = f"{COOKIE}={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age={60 * 60 * 24 * 30}"
        return self.responder(200, {"nome": nome, "admin": admin}, {"Set-Cookie": biscoito})

    def historico(self, q):
        def param(nome):
            return (q.get(nome) or [""])[0].strip()

        filtros, valores = [], []
        # o filtro de dia compara a data no fuso de Brasília (UTC-3)
        for valor, sinal in ((param("de"), ">="), (param("ate"), "<=")):
            if valor:
                try:
                    date.fromisoformat(valor)
                except ValueError:
                    return self.responder(400, {"erro": "Data do filtro inválida."})
                filtros.append(f"date(quando, '-3 hours') {sinal} ?")
                valores.append(valor)
        if param("quem"):
            filtros.append("quem = ?")
            valores.append(param("quem"))
        if param("acao"):
            filtros.append("acao LIKE ?")
            valores.append(param("acao") + "%")

        sql = "SELECT * FROM historico"
        if filtros:
            sql += " WHERE " + " AND ".join(filtros)
        sql += " ORDER BY id DESC LIMIT 500"
        with conectar() as con:
            linhas = []
            for l in con.execute(sql, valores):
                r = dict(l)
                r["antes"] = json.loads(r["antes"]) if r["antes"] else None
                r["depois"] = json.loads(r["depois"]) if r["depois"] else None
                linhas.append(r)
            pessoas = [l[0] for l in con.execute(
                "SELECT DISTINCT quem FROM historico ORDER BY quem COLLATE NOCASE")]
        return self.responder(200, {"historico": linhas, "pessoas": pessoas})

    # ---------- backup (só administrador) ----------

    def backup_info(self):
        with conectar() as con:
            ultimo = con.execute(
                "SELECT quando, quem FROM historico WHERE acao = 'baixou o backup' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            total = con.execute("SELECT COUNT(*) FROM reservas").fetchone()[0]
        return self.responder(200, {"ultimo": dict(ultimo) if ultimo else None, "reservas": total})

    def backup_baixar(self, nome, planilha):
        with trava, conectar() as con:
            reservas = [como_dict(l) for l in con.execute("SELECT * FROM reservas ORDER BY data, id")]
            historico = [dict(l) for l in con.execute("SELECT * FROM historico ORDER BY id")]
            registrar(con, nome, "baixou a planilha" if planilha else "baixou o backup", self.origem())

        unidade = re.sub(r"[^a-z0-9]+", "-", ("miramar " + UNIDADE).lower()).strip("-")
        dia = datetime.now().strftime("%Y-%m-%d")

        if planilha:
            # ; e BOM para o Excel em português abrir certinho
            def cel(v):
                v = "" if v is None else str(v)
                if v[:1] in ("=", "+", "-", "@"):
                    v = "'" + v  # evita que o Excel trate o texto como fórmula
                return '"' + v.replace('"', '""') + '"'

            def hora(iso):  # horário de Brasília, como aparece no sistema
                if not iso:
                    return ""
                try:
                    return (datetime.fromisoformat(iso) - timedelta(hours=3)).strftime("%d/%m/%Y %H:%M")
                except ValueError:
                    return iso

            cab = ["Cliente", "Data", "Pessoas", "Telefone", "Preferência de local", "Jacuzzi",
                   "Registrada por", "Registrada em", "Alterada por", "Alterada em"]
            linhas = [";".join(cel(c) for c in cab)]
            for r in reservas:
                d = date.fromisoformat(r["data"]).strftime("%d/%m/%Y")
                linhas.append(";".join(cel(v) for v in (
                    r["cliente"], d, r["pessoas"], r["telefone"], r["local"],
                    "sim" if r["jacuzzi"] else "não", r["registrado_por"], hora(r["registrado_em"]),
                    r["alterado_por"], hora(r["alterado_em"]))))
            corpo = ("\ufeff" + "\r\n".join(linhas)).encode("utf-8")
            tipo, nome_arquivo = "text/csv; charset=utf-8", f"reservas-{unidade}-{dia}.csv"
        else:
            corpo = json.dumps({
                "sistema": "reservas-miramar",
                "versao": 1,
                "unidade": UNIDADE,
                "gerado_em": agora(),
                "reservas": reservas,
                "historico": historico,
            }, ensure_ascii=False, indent=1).encode("utf-8")
            tipo, nome_arquivo = "application/json", f"backup-{unidade}-{dia}.json"

        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Disposition", f'attachment; filename="{nome_arquivo}"')
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def backup_restaurar(self, nome, dados):
        """Junta o backup ao que já existe: só adiciona o que falta, nunca apaga nem altera."""
        if dados.get("sistema") != "reservas-miramar" or not isinstance(dados.get("reservas"), list):
            return self.responder(422, {"erro": "Esse arquivo não é um backup do sistema de reservas."})

        novas = repetidas = invalidas = hist_novos = 0
        with trava, conectar() as con:
            for r in dados["reservas"]:
                if not isinstance(r, dict):
                    invalidas += 1
                    continue
                reserva, erros = validar(r)
                registrado_por = str(r.get("registrado_por") or "").strip()[:60]
                registrado_em = str(r.get("registrado_em") or "").strip()[:40]
                if erros or not registrado_por or not registrado_em:
                    invalidas += 1
                    continue
                ja = con.execute(
                    """SELECT 1 FROM reservas WHERE cliente = ? AND data = ? AND telefone = ?
                       AND registrado_em = ?""",
                    (reserva["cliente"], reserva["data"], reserva["telefone"], registrado_em),
                ).fetchone()
                if ja:
                    repetidas += 1
                    continue
                reserva.update(
                    registrado_por=registrado_por, registrado_em=registrado_em,
                    alterado_por=(str(r.get("alterado_por"))[:60] if r.get("alterado_por") else None),
                    alterado_em=(str(r.get("alterado_em"))[:40] if r.get("alterado_em") else None),
                )
                con.execute(
                    """INSERT INTO reservas (cliente, data, pessoas, local, telefone, jacuzzi,
                           registrado_por, registrado_em, alterado_por, alterado_em)
                       VALUES (:cliente, :data, :pessoas, :local, :telefone, :jacuzzi,
                               :registrado_por, :registrado_em, :alterado_por, :alterado_em)""",
                    reserva,
                )
                novas += 1

            for h in dados.get("historico") or []:
                if not isinstance(h, dict) or not h.get("quando") or not h.get("quem") or not h.get("acao"):
                    continue
                campos = [str(h.get(k))[:20000] if h.get(k) is not None else None
                          for k in ("quando", "quem", "acao", "reserva_id", "antes", "depois", "ip", "aparelho")]
                ja = con.execute(
                    "SELECT 1 FROM historico WHERE quando = ? AND quem = ? AND acao = ? AND reserva_id IS ?",
                    campos[:4],
                ).fetchone()
                if not ja:
                    con.execute(
                        """INSERT INTO historico (quando, quem, acao, reserva_id, antes, depois, ip, aparelho)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", campos)
                    hist_novos += 1

            registrar(con, nome, f"restaurou um backup ({novas} reservas adicionadas)", self.origem())

        return self.responder(200, {"novas": novas, "repetidas": repetidas,
                                    "invalidas": invalidas, "historico": hist_novos})

    def sair(self):
        tok = self.token()
        if tok:
            with trava, conectar() as con:
                con.execute("DELETE FROM sessoes WHERE token = ?", (tok,))
        return self.responder(200, {"ok": True}, {"Set-Cookie": f"{COOKIE}=; Path=/; Max-Age=0"})

    def listar(self, q):
        def param(nome):
            return (q.get(nome) or [""])[0].strip()

        filtros, valores = [], []

        de, ate = param("de"), param("ate")
        for valor, sinal in ((de, ">="), (ate, "<=")):
            if valor:
                try:
                    date.fromisoformat(valor)
                except ValueError:
                    return self.responder(400, {"erro": "Data do filtro inválida."})
                filtros.append(f"data {sinal} ?")
                valores.append(valor)

        busca = param("busca")
        if busca:
            digitos = re.sub(r"\D", "", busca)
            cond = "cliente LIKE ? COLLATE NOCASE"
            valores.append(f"%{busca}%")
            if digitos:
                cond += (" OR REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(telefone,"
                         "'(',''),')',''),'-',''),' ',''),'+','') LIKE ?")
                valores.append(f"%{digitos}%")
            filtros.append(f"({cond})")

        jac = param("jacuzzi")
        if jac in ("sim", "nao"):
            filtros.append("jacuzzi = ?")
            valores.append(1 if jac == "sim" else 0)

        por = param("por")
        if por:
            filtros.append("registrado_por = ?")
            valores.append(por)

        sql = "SELECT * FROM reservas"
        if filtros:
            sql += " WHERE " + " AND ".join(filtros)
        sql += " ORDER BY data, cliente COLLATE NOCASE"

        with conectar() as con:
            linhas = [como_dict(l) for l in con.execute(sql, valores)]
            equipe = [l[0] for l in con.execute(
                "SELECT DISTINCT registrado_por FROM reservas ORDER BY registrado_por COLLATE NOCASE")]
        return self.responder(200, {"reservas": linhas, "equipe": equipe})


def main():
    preparar_banco()
    servidor = ThreadingHTTPServer(("0.0.0.0", PORTA), Handler)
    print(f"Reservas Miramar{' ' + UNIDADE if UNIDADE else ''} rodando em http://localhost:{PORTA}")
    if not SENHA:
        print("Aviso: sem MIRAMAR_SENHA definida, qualquer pessoa na rede consegue entrar só com o nome.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nAté mais!")


if __name__ == "__main__":
    main()
