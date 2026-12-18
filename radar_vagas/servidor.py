"""Servidor do painel: mostra os relatórios de saida/ e recebe as marcações de candidatura.

GET  /api/acompanhamento/<candidato>  -> acompanhamento.json
POST /api/acompanhamento/<candidato>  -> {chave, status?, data_candidatura?, obs?, info?}

Segurança:
- Só arquivos do painel saem (índice, página, planilha, CSV, currículos). perfil.json, avaliações,
  acompanhamento bruto e cache ficam de fora; não há listagem de pastas.
- Com rede_local = true, quem acessa de outro aparelho precisa da senha do link (?t=...), que fica num cookie.
  Neste computador (localhost) não pede senha.
- O POST só aceita JSON vindo da própria página (confere Origin x Host).
"""
from __future__ import annotations

import json
import re
import secrets
import socket
import sys
import urllib.parse as up
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from . import acompanhamento as acomp
from .config import SAIDA
from .relatorio import atualizar_xlsx, salvar_indice

ROTA_API = re.compile(r"^/api/acompanhamento/([a-z0-9-]{1,80})$")
PERMITIDO = re.compile(r"^/(index\.html)?$"
                       r"|^/[a-z0-9-]{1,80}/(index\.html)?$"
                       r"|^/[a-z0-9-]{1,80}/vagas\.(xlsx|csv)$"
                       r"|^/[a-z0-9-]{1,80}/curriculos/[^/.][^/]*$")
COOKIE = "radar_t"


def senha() -> str:
    arq = SAIDA / "_senha.txt"
    if not arq.exists():
        SAIDA.mkdir(exist_ok=True)
        arq.write_text(secrets.token_urlsafe(12), encoding="utf-8")
    return arq.read_text(encoding="utf-8").strip()


class Manipulador(SimpleHTTPRequestHandler):
    senha = ""

    def _local(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _autorizado(self) -> bool:
        if self._local():
            return True
        for parte in self.headers.get("Cookie", "").split(";"):
            nome, _, valor = parte.strip().partition("=")
            if nome == COOKIE and secrets.compare_digest(valor, self.senha):
                return True
        return False

    def _negar(self) -> None:
        corpo = ("<!DOCTYPE html><meta charset='utf-8'><p style='font:18px system-ui;margin:40px'>"
                 "Abra o painel pelo link com a senha que aparece na janela do <b>servir</b>.</p>").encode("utf-8")
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _caminho(self) -> tuple[str, dict]:
        partes = up.urlsplit(self.path)
        return up.unquote(partes.path), up.parse_qs(partes.query)

    def _pasta(self, caminho: str):
        m = ROTA_API.match(caminho)
        if not m:
            return None
        pasta = SAIDA / m.group(1)
        return pasta if (pasta / "index.html").exists() else None

    def _json(self, codigo: int, dados) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def do_GET(self):
        caminho, query = self._caminho()
        t = (query.get("t") or [""])[0]
        if t and secrets.compare_digest(t, self.senha):
            self.send_response(303)  # guarda a senha num cookie e tira ela da barra de endereço
            self.send_header("Set-Cookie", f"{COOKIE}={self.senha}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
            self.send_header("Location", up.quote(caminho))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not self._autorizado():
            return self._negar()
        if caminho.startswith("/api/"):
            pasta = self._pasta(caminho)
            return self._json(200, acomp.carregar(pasta)) if pasta else self._json(404, {"erro": "candidato não encontrado"})
        if not PERMITIDO.match(caminho):
            return self.send_error(404)
        return super().do_GET()

    def do_HEAD(self):
        caminho, _ = self._caminho()
        if not self._autorizado() or not PERMITIDO.match(caminho):
            return self.send_error(404)
        return super().do_HEAD()

    def do_POST(self):
        caminho, _ = self._caminho()
        if not self._autorizado():
            return self._json(403, {"erro": "sem senha"})
        origem = self.headers.get("Origin")
        if origem and up.urlsplit(origem).netloc != self.headers.get("Host"):
            return self._json(403, {"erro": "origem não permitida"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(415, {"erro": "envie JSON"})
        pasta = self._pasta(caminho)
        if not pasta:
            return self._json(404, {"erro": "candidato não encontrado"})
        try:
            tam = int(self.headers.get("Content-Length") or 0)
            if tam <= 0 or tam > 20000:
                raise ValueError("tamanho inválido")
            d = json.loads(self.rfile.read(tam))
            if not isinstance(d, dict):
                raise ValueError("o JSON deve ser um objeto")
            reg = acomp.atualizar(pasta, d.get("chave"), status=d.get("status"),
                                  data_candidatura=d.get("data_candidatura"), obs=d.get("obs"), info=d.get("info"))
        except (ValueError, json.JSONDecodeError) as e:
            return self._json(400, {"erro": str(e)})
        except Exception as e:  # nunca fechar a conexão sem resposta
            return self._json(500, {"erro": f"não consegui gravar ({type(e).__name__})"})
        try:
            if atualizar_xlsx(pasta / "vagas.xlsx", d["chave"], reg):
                acomp.marcar_planilha(pasta, {d["chave"]: reg})
        except PermissionError:
            pass  # Excel aberto: o acompanhamento.json já guardou; a planilha se atualiza no próximo analisar
        except Exception as e:
            self.log_message("planilha não atualizada: %s", e)
        return self._json(200, acomp.carregar(pasta))

    def list_directory(self, path):
        self.send_error(404)
        return None

    def log_message(self, fmt, *args):  # registra só as gravações do painel
        if self.command == "POST" and sys.stderr is not None:
            super().log_message(fmt, *args)


def ip_local() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def servir(porta: int, rede_local: bool = True) -> None:
    SAIDA.mkdir(exist_ok=True)
    if not (SAIDA / "index.html").exists():
        salvar_indice(SAIDA)  # página inicial mesmo antes da primeira análise
    Manipulador.senha = senha()
    endereco = "0.0.0.0" if rede_local else "127.0.0.1"
    srv = ThreadingHTTPServer((endereco, porta), partial(Manipulador, directory=str(SAIDA)))
    print(f"Radar de vagas no ar:\n  neste computador: http://localhost:{porta}")
    if rede_local:
        print(f"  no celular ou em outro computador da casa (link com senha):\n"
              f"    http://{ip_local()}:{porta}/?t={Manipulador.senha}\n"
              f"  Quem tiver esse link vê seus currículos: não compartilhe. Para trocar a senha, apague saida/_senha.txt.")
    print("Ctrl+C para parar.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
