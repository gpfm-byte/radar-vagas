"""Estruturas de dados do Radar de Vagas."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import BaseModel, Field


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


# ---- Saídas estruturadas pedidas ao Claude ----

class Perfil(BaseModel):
    """Perfil do candidato extraído do currículo."""

    nome: str
    resumo: str = Field(description="2 a 3 frases sobre o candidato, em português")
    nivel: str = Field(description="estágio, júnior, pleno ou sênior")
    anos_experiencia: float
    localizacao: str
    idiomas: list[str] = Field(description="idioma e nível, ex.: 'Inglês fluente'")
    ferramentas: list[str]
    areas: list[str] = Field(description="áreas de atuação em que o candidato se encaixa")
    cargos_alvo: list[str] = Field(description="6 a 10 cargos realistas para o perfil, no idioma em que aparecem nos anúncios")
    termos_busca: list[str] = Field(
        description="10 a 16 termos curtos de busca (2 a 4 palavras) em inglês e português, "
        "ex.: 'operations analyst', 'analista de dados'"
    )
    preferencias: str = Field(description="modelo de trabalho e objetivos declarados no currículo")


class Avaliacao(BaseModel):
    """Avaliação de compatibilidade de uma vaga com o perfil."""

    chave: str
    nota: int = Field(description="0 a 100")
    porque: str = Field(description="uma frase: o que bate e o que falta")
    lacunas: str = Field(description="requisitos da vaga que o currículo não mostra; vazio se nenhum")
    aceita_candidato: Literal["sim", "não", "incerto"] = Field(
        description="a vaga aceita quem mora no país do candidato?"
    )
    salario_informado: str = Field(description="faixa salarial do anúncio; vazio se o anúncio não informa")
    pedida_salarial: str = Field(
        description="se o anúncio não informa salário: valor a pedir, com moeda, período e regime; senão vazio"
    )
    base_pedida: str = Field(description="de onde vem a pedida (faixa de mercado estimada); vazio se não houver pedida")
    curriculo_recomendado: str = Field(description="qual versão do currículo enviar (idioma)")


class LoteAvaliacoes(BaseModel):
    avaliacoes: list[Avaliacao]


@dataclass
class Resultado:
    vaga: Vaga
    avaliacao: dict = field(default_factory=dict)
