"""LinkedIn: busca pública de vagas (sem login) e links de busca para abrir no navegador.

A busca usa as páginas públicas que o LinkedIn mostra para quem não está logado.
Os Termos de Uso do LinkedIn proíbem coleta automatizada; por isso o volume é baixo,
há pausas entre pedidos e o módulo pode ser desligado em config.toml (fontes.linkedin).
Nenhuma conta é usada, então o risco é o LinkedIn bloquear o IP por um tempo, não a conta.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import urllib.parse as up

from .modelos import Vaga
from .rede import baixar, html_para_texto, pagina_de_login

GEO_ID = {"brasil": "106057199", "brazil": "106057199"}
BUSCA = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?"
DETALHE = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"


def _parametros(termo: str, pais: str, remoto: bool, dias: int, extra: dict | None = None) -> dict:
    p = {"keywords": termo, "location": pais, "f_TPR": f"r{dias * 86400}", "sortBy": "DD"}
    if GEO_ID.get(pais.lower()):
        p["geoId"] = GEO_ID[pais.lower()]
    if remoto:
        p["f_WT"] = "2"
    p.update(extra or {})
    return p


def link_busca(termo: str, pais: str, remoto: bool = True, dias: int = 7, extra: dict | None = None) -> str:
    """Link para abrir a busca no navegador (página normal do LinkedIn)."""
    return "https://www.linkedin.com/jobs/search/?" + up.urlencode(_parametros(termo, pais, remoto, dias, extra))


def _g(padrao: str, texto: str) -> str:
    m = re.search(padrao, texto, re.S)
    return re.sub(r"\s+", " ", html_para_texto(m.group(1))).strip() if m else ""


_bloqueado = False  # disjuntor: depois de um bloqueio, o LinkedIn fica de fora até o fim da execução


def _bloqueio(status: int, final: str, log) -> bool:
    global _bloqueado
    if status in (429, 999) or pagina_de_login(final):
        if not _bloqueado:
            log(f"  LinkedIn: bloqueou o acesso (HTTP {status}); parando o LinkedIn nesta execução")
        _bloqueado = True
    return _bloqueado


def buscar(termos: list[str], pais: str, remoto: bool, dias: int, log=print) -> list[Vaga]:
    vagas: dict[str, Vaga] = {}
    for termo in termos:
        if _bloqueado:
            break
        url = BUSCA + up.urlencode(_parametros(termo, pais, remoto, dias, {"start": "0"}))
        status, final, corpo = baixar(url, navegador=True, tentativas=3, espera=4)
        if _bloqueio(status, final, log):
            break
        if status != 200:
            log(f"  LinkedIn: busca '{termo}' devolveu HTTP {status}; pulando")
            continue
        for card in corpo.split("<li>")[1:]:
            jid = re.search(r"urn:li:jobPosting:(\d+)", card)
            if not jid:
                continue
            jid = jid.group(1)
            vagas[jid] = Vaga(
                fonte="LinkedIn",
                titulo=_g(r'base-search-card__title">(.*?)</h3>', card),
                empresa=_g(r'base-search-card__subtitle">(.*?)</h4>', card),
                local=_g(r'job-search-card__location">(.*?)</span>', card),
                publicada=(re.search(r'datetime="([\d-]+)"', card) or [None, ""])[1],
                url=f"https://www.linkedin.com/jobs/view/{jid}/",
                tipo="Remoto" if remoto else "",
            )
        time.sleep(3)
    log(f"  LinkedIn: {len(vagas)} vagas em {len(termos)} buscas")
    return list(vagas.values())


def completar_descricoes(vagas: list[Vaga], limite: int, log=print) -> None:
    """Busca a descrição completa das primeiras `limite` vagas do LinkedIn da lista (já ordenada)."""
    feitas = bloqueios = 0
    for v in vagas:
        if _bloqueado:
            break
        if v.fonte != "LinkedIn" or v.descricao or feitas >= limite:
            continue
        jid = re.search(r"/jobs/view/(\d+)", v.url).group(1)
        status, final, corpo = baixar(DETALHE.format(id=jid), ttl_horas=72, navegador=True, tentativas=3, espera=8)
        feitas += 1
        if _bloqueio(status, final, log):
            bloqueios += 1
            break
        if status == 200:
            v.descricao = _g(r'show-more-less-html__markup[^>]*>(.*?)</div>', corpo)
            crit = re.findall(r'description__job-criteria-subheader">(.*?)</h3>.*?'
                              r'description__job-criteria-text[^>]*>(.*?)</span>', corpo, re.S)
            extras = "; ".join(f"{html_para_texto(a).strip()}: {html_para_texto(b).strip()}" for a, b in crit)
            if extras:
                v.descricao += f"\n\n{extras}"
            if "closed-job" in corpo or "No longer accepting applications" in corpo:
                v.aberta = "Encerrada"
        elif status == 404:
            v.aberta = "Encerrada"
        else:
            bloqueios += 1
        time.sleep(5)
    if feitas:
        log(f"  LinkedIn: {feitas} descrições pedidas, {bloqueios} bloqueadas (essas vagas são avaliadas só pelo título)")


def data_valida(publicada: str, dias: int) -> bool:
    try:
        return (dt.date.today() - dt.date.fromisoformat(publicada[:10])).days <= dias
    except ValueError:
        return True
