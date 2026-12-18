"""Pedida salarial por tabela de faixas de mercado (salarios.toml), sem IA.

A pedida fica a 60% da faixa (posicao_na_faixa), o ponto que mais se aproximou de 20 pedidas sugeridas pelo Claude
(diferença média de 9%),
e sobe 10 pontos da faixa quando a vaga exige um idioma que você fala com fluência. Sem faixa que combine com a
vaga, o programa deixa a pedida em branco e diz isso.
"""
from __future__ import annotations

import re
import tomllib

from .config import SALARIOS
from .perfil import norm, tem

_faixas: list[dict] | None = None


def faixas() -> list[dict]:
    global _faixas
    if _faixas is None:
        _faixas = tomllib.loads(SALARIOS.read_text(encoding="utf-8-sig")).get("faixa", []) if SALARIOS.exists() else []
    return _faixas


def contrato(v, s: dict) -> str:
    tit, desc = norm(v.titulo), norm(v.descricao)
    if s.get("estagio"):
        return "estagio"
    if re.search(r"\b(pj|cnpj|pessoa juridica)\b", desc):
        return "pj"
    titulo_ingles = not desc and re.search(r"\b(coordinator|specialist|analyst|associate|manager|assistant|operations|support)\b", tit) \
        and not re.search(r"\b(analista|assistente|coordenador\w*|especialista|gerente|de|do|da)\b", tit)
    if s.get("lang") in ("en", "es") or titulo_ingles or re.search(r"us\$|usd|\bcontractor\b", desc):
        return "internacional"
    return "clt"


def _fmt(valor: float, moeda: str) -> str:
    passo = 100 if moeda == "R$" else 50
    return f"{moeda} {round(valor / passo) * passo:,.0f}".replace(",", ".")


def pedida(v, s: dict, pos_padrao: float = 0.6) -> tuple[str, str]:
    """Devolve (pedida, base). Vazio quando a vaga já informa salário."""
    if v.salario:
        return "", ""
    tipo = contrato(v, s)
    tit, desc = norm(v.titulo), norm(v.descricao)
    aceitos = {"estagio": ["estagio"], "pj": ["pj", "clt"], "clt": ["clt", "pj"], "internacional": ["internacional"]}[tipo]
    melhor, pontos = None, 0
    for f in faixas():
        if f.get("contrato") not in aceitos:
            continue
        p = 3 * sum(tem(w, tit) for w in f["palavras"]) + min(2, sum(tem(w, desc) for w in f["palavras"]))
        p += 1 if f["contrato"] == tipo else 0
        if p > pontos:
            melhor, pontos = f, p
    if not melhor or pontos < 3:
        return "", "Sem faixa de referência para este tipo de vaga em salarios.toml."
    pos = min(1.0, pos_padrao + (0.1 if s.get("idioma_tem") and tipo != "estagio" else 0))
    valor = melhor["min"] + pos * (melhor["max"] - melhor["min"])
    rotulo = {"clt": " (CLT)", "pj": " (PJ)", "estagio": " (bolsa)", "internacional": ""}[tipo]
    base = (f"{melhor['nome']}: {_fmt(melhor['min'], melhor['moeda'])} a {_fmt(melhor['max'], melhor['moeda'])}/mês "
            f"({melhor['fonte']}). Pedida a {pos:.0%} da faixa.")
    return f"{_fmt(valor, melhor['moeda'])}/mês{rotulo}", base
