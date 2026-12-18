"""Filtros e pré-nota por palavra-chave (usada para ordenar antes da IA e no modo sem IA)."""
from __future__ import annotations

import re
import unicodedata

from .linkedin import data_valida
from .modelos import Vaga


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def deduplicar(vagas: list[Vaga]) -> list[Vaga]:
    """Junta repetidas. A primeira ocorrência fica (chave estável); só herda a descrição mais longa.

    Primeiro pela URL. Pelo nome, só com empresa preenchida e mesmo local, e nunca para links.txt."""
    out: list[Vaga] = []
    por_url: dict[str, Vaga] = {}
    por_nome: dict[str, Vaga] = {}
    for v in vagas:
        nome = _norm(f"{v.empresa}|{v.titulo}|{v.local}") if v.empresa.strip() and v.fonte != "links.txt" else None
        atual = por_url.get(v.chave) or (por_nome.get(nome) if nome else None)
        if atual is None:
            out.append(v)
            por_url[v.chave] = v
            if nome:
                por_nome[nome] = v
        elif len(v.descricao) > len(atual.descricao):
            atual.descricao = v.descricao
            atual.salario = atual.salario or v.salario
    return out


def local_aceito(v: Vaga, aceitos: list[str], pais: str) -> bool:
    if v.fonte in ("links.txt", "Greenhouse", "Lever", "Ashby") and not v.local:
        return True
    texto = _norm(v.local)
    if not texto.strip():
        return True
    return any(_norm(a) in texto for a in aceitos + [pais])


def filtrar(vagas: list[Vaga], cfg: dict, log=print) -> list[Vaga]:
    b = cfg["busca"]
    excl = [_norm(x) for x in b["termos_excluir"]]
    out, motivos = [], {"local": 0, "data": 0, "senioridade": 0}
    for v in vagas:
        manual = v.fonte == "links.txt"
        if not manual and not local_aceito(v, b["locais_aceitos"], b["pais"]):
            motivos["local"] += 1
            continue
        if not manual and v.publicada and not data_valida(v.publicada, b["dias_max"]):
            motivos["data"] += 1
            continue
        tit = f" {_norm(v.titulo)} "
        if not manual and any(re.search(rf"(?<![a-z]){re.escape(x)}(?![a-z])", tit) for x in excl):
            motivos["senioridade"] += 1
            continue
        out.append(v)
    log(f"  Filtro: {len(out)} vagas ficaram (fora: {motivos['local']} por local, "
        f"{motivos['data']} por data, {motivos['senioridade']} por senioridade)")
    return out


def pre_nota(v: Vaga, termos: list[str], ferramentas: list[str], pais: str) -> int:
    """Nota 0-100 por palavra-chave. Grosseira de propósito: serve para ordenar."""
    tit, desc = _norm(v.titulo), _norm(v.descricao)
    nota = 0
    if any(_norm(t) in tit for t in termos):
        nota += 45
    else:
        palavras = {w for t in termos for w in _norm(t).split() if len(w) > 3}
        nota += min(25, 8 * sum(w in tit for w in palavras))
    nota += min(30, 6 * sum(_norm(f) in desc for f in ferramentas if f))
    loc = _norm(v.local)
    if _norm(pais) in loc or "brazil" in loc:
        nota += 15
    elif any(x in loc for x in ("latam", "latin", "south america", "americas")):
        nota += 10
    if v.descricao:
        nota += 10
    return min(100, nota)
