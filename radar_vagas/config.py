"""Leitura da configuração e caminhos do projeto."""
from __future__ import annotations

import os
import shutil
import sys
import tomllib
from pathlib import Path


def _raiz() -> Path:
    """Pasta dos dados. No .exe do Windows fica em Documentos/Radar de Vagas; no código-fonte, na pasta do projeto."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent.parent
    docs = Path(os.environ.get("USERPROFILE") or Path.home()) / "Documents"
    raiz = (docs if docs.is_dir() else Path.home()) / "Radar de Vagas"
    raiz.mkdir(parents=True, exist_ok=True)
    embutidos = Path(getattr(sys, "_MEIPASS", ""))
    for nome in ("config.toml", "salarios.toml"):  # na primeira vez, copia os arquivos padrão para a pasta
        if not (raiz / nome).exists() and (embutidos / nome).exists():
            shutil.copy2(embutidos / nome, raiz / nome)
    (raiz / "curriculos").mkdir(exist_ok=True)
    return raiz


RAIZ = _raiz()
CURRICULOS = RAIZ / "curriculos"
SAIDA = RAIZ / "saida"
LINKS = RAIZ / "links.txt"
SALARIOS = RAIZ / "salarios.toml"

PADRAO = {
    "perfil": {"ferramentas_extras": [], "anos_experiencia": -1},
    "salario": {"posicao_na_faixa": 0.6},
    "busca": {"pais": "Brasil", "locais_aceitos": [], "termos_extras": [], "termos_excluir": [],
              "dias_max": 30, "max_termos": 8},
    "fontes": {"linkedin": True, "linkedin_somente_remoto": True, "linkedin_descricoes": 25,
               "remotive": True, "himalayas": True, "jobicy": True, "links_manuais": True,
               "greenhouse": [], "lever": [], "ashby": []},
    "servidor": {"porta": 8765, "rede_local": True},
}


def carregar(caminho: Path | None = None) -> dict:
    caminho = caminho or RAIZ / "config.toml"
    dados = tomllib.loads(caminho.read_text(encoding="utf-8-sig")) if caminho.exists() else {}
    cfg = {}
    for secao, valores in PADRAO.items():
        cfg[secao] = {**valores, **dados.get(secao, {})}
    return cfg
