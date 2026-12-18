"""Pedidos HTTP com cache em disco e conversão de HTML em texto."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
from html.parser import HTMLParser
from pathlib import Path

import httpx

from .config import SAIDA

CACHE = SAIDA / "_cache" / "http"
UA_NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
UA_PROGRAMA = "radar-vagas/1.0 (uso pessoal)"

_cliente = httpx.Client(timeout=25, follow_redirects=True)


def _arquivo(url: str) -> Path:
    return CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".json")


def baixar(url: str, *, ttl_horas: float = 6, navegador: bool = False, tentativas: int = 1,
           espera: float = 0) -> tuple[int, str, str]:
    """Devolve (status, url_final, corpo). Resultados 200 ficam em cache por ttl_horas."""
    arq = _arquivo(url)
    if ttl_horas and arq.exists():
        try:
            dados = json.loads(arq.read_text(encoding="utf-8"))
            if time.time() - dados["t"] < ttl_horas * 3600:
                return dados["status"], dados["final"], dados["corpo"]
        except (ValueError, KeyError, OSError):
            pass  # cache corrompido: baixa de novo
    cab = {"User-Agent": UA_NAVEGADOR if navegador else UA_PROGRAMA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
    status, final, corpo = 0, url, ""
    for i in range(max(1, tentativas)):
        if espera:
            time.sleep(espera * (i + 1))
        try:
            r = _cliente.get(url, headers=cab)
            status, final, corpo = r.status_code, str(r.url), r.text
        except httpx.HTTPError as e:
            status, corpo = 0, str(e)
        if status != 429:
            break
    if status == 200 and ttl_horas and not pagina_de_login(final):
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = arq.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"t": time.time(), "status": status, "final": final, "corpo": corpo}),
                       encoding="utf-8")
        try:
            os.replace(tmp, arq)
        except OSError:
            tmp.unlink(missing_ok=True)
    return status, final, corpo


def pagina_de_login(url_final: str) -> bool:
    return any(x in url_final for x in ("authwall", "/login", "/checkpoint", "/signup"))


def baixar_json(url: str, **kw):
    status, _, corpo = baixar(url, **kw)
    if status != 200:
        raise RuntimeError(f"HTTP {status} em {url}")
    return json.loads(corpo)


class _Extrator(HTMLParser):
    BLOCO = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "tr", "section"}
    IGNORAR = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self._ignorando = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORAR:
            self._ignorando += 1
        elif tag in self.BLOCO:
            self.partes.append("\n")
        if tag == "li":
            self.partes.append("- ")

    def handle_endtag(self, tag):
        if tag in self.IGNORAR and self._ignorando:
            self._ignorando -= 1
        elif tag in self.BLOCO:
            self.partes.append("\n")

    def handle_data(self, data):
        if not self._ignorando:
            self.partes.append(data)


def html_para_texto(conteudo: str) -> str:
    if not conteudo:
        return ""
    if "&lt;" in conteudo and "<" not in conteudo:  # Greenhouse manda HTML escapado
        conteudo = html.unescape(conteudo)
    ex = _Extrator()
    ex.feed(conteudo)
    t = "".join(ex.partes)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()
