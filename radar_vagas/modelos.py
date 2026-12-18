"""Estruturas de dados do Radar de Vagas."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass


@dataclass
class Vaga:
    """Uma vaga coletada de qualquer fonte."""

    fonte: str
    titulo: str
    empresa: str
    url: str
    local: str = ""
    descricao: str = ""
    publicada: str = ""  # AAAA-MM-DD
    salario: str = ""
    tipo: str = ""
    aberta: str = "Sim"  # Sim | Encerrada | Verificar
    credito: str = ""  # link da fonte, exigido por Remotive e Jobicy

    @property
    def chave(self) -> str:
        base = self.url.split("?")[0].rstrip("/").lower() or f"{self.empresa}|{self.titulo}".lower()
        return hashlib.sha1(base.encode()).hexdigest()[:16]

    def para_dict(self) -> dict:
        d = asdict(self)
        d["chave"] = self.chave
        return d
