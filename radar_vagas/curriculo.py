"""Descoberta e leitura dos currículos.

Cada candidato é uma subpasta de curriculos/ (com uma ou mais versões do currículo,
por exemplo em português, inglês e espanhol) ou um arquivo solto em curriculos/.
"""
from __future__ import annotations

import base64
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .config import CURRICULOS

EXTENSOES = {".pdf", ".docx", ".txt", ".md"}
IGNORAR = {"leia-me", "leiame", "readme"}


@dataclass
class Candidato:
    slug: str
    arquivos: list[Path]

    @property
    def principal(self) -> Path:
        """Versão mais recente: é dela que o perfil sai."""
        return max(self.arquivos, key=lambda p: p.stat().st_mtime)

    @property
    def assinatura(self) -> str:
        h = hashlib.sha1()
        for p in sorted(self.arquivos):
            h.update(p.name.encode())
            h.update(p.read_bytes())
        return h.hexdigest()[:16]


def slugify(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") or "candidato"


def listar(pasta: Path = CURRICULOS) -> list[Candidato]:
    if not pasta.exists():
        return []
    cands = []
    for item in sorted(pasta.iterdir()):
        if item.is_dir():
            arqs = [p for p in sorted(item.iterdir()) if p.suffix.lower() in EXTENSOES]
            if arqs:
                cands.append(Candidato(slugify(item.name), arqs))
        elif item.suffix.lower() in EXTENSOES and item.stem.lower() not in IGNORAR:
            cands.append(Candidato(slugify(item.stem), [item]))
    return cands


def texto(caminho: Path) -> str:
    """Texto puro do currículo (usado no modo sem IA e para .docx/.txt no modo com IA)."""
    suf = caminho.suffix.lower()
    if suf == ".docx":
        import docx

        doc = docx.Document(str(caminho))
        return "\n".join(p.text for p in doc.paragraphs)
    if suf == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            return ""
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(caminho)).pages)
    return caminho.read_text(encoding="utf-8", errors="ignore")


def bloco_para_claude(caminho: Path) -> dict:
    """Bloco de conteúdo da API: PDF vai inteiro como documento; o resto vai como texto."""
    if caminho.suffix.lower() == ".pdf":
        dados = base64.standard_b64encode(caminho.read_bytes()).decode()
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": dados},
                "title": caminho.name}
    return {"type": "text", "text": f"Currículo ({caminho.name}):\n\n{texto(caminho)}"}


def idioma_provavel(caminho: Path) -> str:
    nome = caminho.stem.lower()
    if re.search(r"(^|[_\-\s])(en|eng|english|ingles)([_\-\s]|$)", nome):
        return "Inglês"
    if re.search(r"(^|[_\-\s])(es|esp|espanol|spanish)([_\-\s]|$)", nome):
        return "Espanhol"
    return "Português"
