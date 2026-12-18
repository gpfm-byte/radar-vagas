"""Leitura da configuração e caminhos do projeto."""
from __future__ import annotations

import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CURRICULOS = RAIZ / "curriculos"
SAIDA = RAIZ / "saida"
LINKS = RAIZ / "links.txt"

PADRAO = {
    "ia": {"usar_ia": True, "modelo": "claude-opus-5-5", "esforco": "medium",
           "vagas_por_lote": 8, "max_vagas_analisadas": 60},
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
