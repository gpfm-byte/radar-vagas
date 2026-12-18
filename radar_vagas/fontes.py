"""Coletores de vagas: APIs públicas, quadros de vagas de empresas e links avulsos."""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse as up

from . import linkedin
from .config import LINKS
from .modelos import Vaga
from .rede import baixar, baixar_json, html_para_texto


def _data(valor) -> str:
    if valor in (None, ""):
        return ""
    if isinstance(valor, (int, float)) or str(valor).isdigit():
        n = float(valor)
        return dt.datetime.fromtimestamp(n / 1000 if n > 1e11 else n, dt.timezone.utc).date().isoformat()
    return str(valor)[:10]


PERIODOS = {"monthly": "mês", "month": "mês", "yearly": "ano", "year": "ano", "annual": "ano", "annually": "ano",
            "hourly": "hora", "hour": "hora", "weekly": "semana", "week": "semana", "daily": "dia", "day": "dia",
            "per_month": "mês", "per_year": "ano", "per_hour": "hora"}


def _locais(lista) -> str:
    lista = [x for x in (lista or []) if x]
    if len(lista) <= 5:
        return ", ".join(lista)
    destaque = [x for x in lista if x.lower() in ("brazil", "brasil")] or lista[:2]
    return f"{', '.join(destaque)} e mais {len(lista) - len(destaque)} países"


def _faixa(mn, mx, moeda="", periodo="") -> str:
    if not mn and not mx:
        return ""
    fmt = lambda v: f"{float(v):,.0f}".replace(",", ".")
    faixa = f"{fmt(mn)} a {fmt(mx)}" if mn and mx else fmt(mn or mx)
    periodo = PERIODOS.get(str(periodo).lower().replace(" ", "_"), str(periodo).lower()) if periodo else ""
    return " ".join(x for x in (moeda, faixa, f"por {periodo}" if periodo else "") if x)


# ---- Agregadores ----

def _casa(titulo: str, termos: list[str]) -> bool:
    """O título contém o termo inteiro, ou todas as palavras relevantes de um dos termos."""
    t = titulo.lower()
    for termo in termos:
        palavras = [w for w in re.findall(r"\w+", termo.lower()) if len(w) > 2]
        if termo.lower() in t or (palavras and all(w in t for w in palavras)):
            return True
    return False


def remotive(termos: list[str]) -> list[Vaga]:
    # A Remotive pede no máximo ~4 chamadas por dia. Sem `search` ela devolve só as 12 vagas mais recentes,
    # então busca os 3 primeiros termos e guarda cada resposta por 24 h (no máximo 3 chamadas por dia).
    out = []
    for termo in termos[:3]:
        d = baixar_json("https://remotive.com/api/remote-jobs?" + up.urlencode({"search": termo, "limit": 50}),
                        ttl_horas=24)
        out += _remotive(d)
    return out


def _remotive(d: dict) -> list[Vaga]:
    return [Vaga(fonte="Remotive", titulo=j["title"], empresa=j["company_name"], url=j["url"],
                 local=j.get("candidate_required_location", ""), descricao=html_para_texto(j.get("description", "")),
                 publicada=_data(j.get("publication_date")), salario=j.get("salary") or "",
                 tipo=j.get("job_type", ""), credito="https://remotive.com") for j in d.get("jobs", [])]


def himalayas(termo: str, pais: str) -> list[Vaga]:
    q = {"q": termo}
    if pais.lower() in ("brasil", "brazil"):
        q["country"] = "Brazil"
    d = baixar_json("https://himalayas.app/jobs/api/search?" + up.urlencode(q))
    out = []
    for j in d.get("jobs", []):
        out.append(Vaga(fonte="Himalayas", titulo=j["title"], empresa=j.get("companyName", ""),
                        url=j.get("applicationLink") or j.get("guid", ""),
                        local=_locais(j.get("locationRestrictions")) or "Worldwide",
                        descricao=html_para_texto(j.get("description", "")), publicada=_data(j.get("pubDate")),
                        salario=_faixa(j.get("minSalary"), j.get("maxSalary"), j.get("currency", ""),
                                       j.get("salaryPeriod", "")),
                        tipo=j.get("employmentType", ""), credito="https://himalayas.app"))
    return out


def jobicy(termos: list[str]) -> list[Vaga]:
    out = []
    for geo in ("latam", "brazil"):
        d = baixar_json("https://jobicy.com/api/jobs?" + up.urlencode({"count": 100, "geo": geo}), ttl_horas=12)
        for j in d.get("jobs", []):
            out.append(Vaga(fonte="Jobicy", titulo=j["jobTitle"], empresa=j.get("companyName", ""), url=j["url"],
                            local=j.get("jobGeo", ""), descricao=html_para_texto(j.get("jobDescription", "")),
                            publicada=_data(j.get("pubDate")),
                            salario=_faixa(j.get("salaryMin") or j.get("annualSalaryMin"),
                                           j.get("salaryMax") or j.get("annualSalaryMax"),
                                           j.get("salaryCurrency", ""), j.get("salaryPeriod", "")),
                            tipo=", ".join(j.get("jobType") or []), credito="https://jobicy.com"))
    return [v for v in out if _casa(v.titulo, termos)]


# ---- Quadros de vagas de empresas ----

def greenhouse(quadro: str) -> list[Vaga]:
    d = baixar_json(f"https://boards-api.greenhouse.io/v1/boards/{quadro}/jobs?content=true")
    return [_gh(j) for j in d.get("jobs", [])]


def _gh(j: dict) -> Vaga:
    return Vaga(fonte="Greenhouse", titulo=j["title"], empresa=j.get("company_name", ""), url=j["absolute_url"],
                local=(j.get("location") or {}).get("name", ""), descricao=html_para_texto(j.get("content", "")),
                publicada=_data(j.get("first_published") or j.get("updated_at")))


def lever(quadro: str) -> list[Vaga]:
    d = baixar_json(f"https://api.lever.co/v0/postings/{quadro}?mode=json")
    return [_lv(j, quadro) for j in d]


def _lv(j: dict, quadro: str) -> Vaga:
    s = j.get("salaryRange") or {}
    texto = "\n\n".join(x for x in (j.get("descriptionPlain", ""),
                                    "\n".join(f"{l.get('text')}:\n{html_para_texto(l.get('content', ''))}"
                                              for l in j.get("lists", [])),
                                    j.get("additionalPlain", "")) if x)
    return Vaga(fonte="Lever", titulo=j["text"], empresa=quadro, url=j["hostedUrl"],
                local=(j.get("categories") or {}).get("location", "") or j.get("country", ""), descricao=texto,
                publicada=_data(j.get("createdAt")),
                salario=_faixa(s.get("min"), s.get("max"), s.get("currency", ""), s.get("interval", "")),
                tipo=j.get("workplaceType", ""))


def ashby(quadro: str) -> list[Vaga]:
    d = baixar_json(f"https://api.ashbyhq.com/posting-api/job-board/{quadro}?includeCompensation=true")
    return [_ab(j, quadro) for j in d.get("jobs", []) if j.get("isListed", True)]


def _ab(j: dict, quadro: str) -> Vaga:
    locais = [j.get("location", "")] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
    comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
    return Vaga(fonte="Ashby", titulo=j["title"], empresa=quadro, url=j["jobUrl"], local=_locais(locais),
                descricao=j.get("descriptionPlain", ""), publicada=_data(j.get("publishedAt")), salario=comp,
                tipo=j.get("workplaceType", ""))


# ---- Links avulsos (links.txt) ----

def links_manuais(log=print) -> list[Vaga]:
    if not LINKS.exists():
        return []
    urls = [l.strip() for l in LINKS.read_text(encoding="utf-8-sig").splitlines()
            if l.strip().startswith("http")]
    out = []
    for url in urls:
        try:
            out.append(_link(url))
        except Exception as e:  # um link ruim não derruba a execução
            log(f"  links.txt: falha em {url}: {e}")
            out.append(Vaga(fonte="links.txt", titulo="(não foi possível ler)", empresa="", url=url, aberta="Verificar"))
    if urls:
        log(f"  links.txt: {len(out)} links lidos")
    return out


def _link(url: str) -> Vaga:
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url)
    if m:
        st, _, corpo = baixar(f"https://boards-api.greenhouse.io/v1/boards/{m[1]}/jobs/{m[2]}?content=true")
        if st != 200:
            return Vaga(fonte="Greenhouse", titulo="(vaga encerrada)", empresa=m[1], url=url, aberta="Encerrada")
        v = _gh(json.loads(corpo)); v.fonte = "links.txt"; return v
    m = re.search(r"jobs\.lever\.co/([\w-]+)/([\w-]{36})", url)
    if m:
        st, _, corpo = baixar(f"https://api.lever.co/v0/postings/{m[1]}/{m[2]}?mode=json")
        if st != 200:
            return Vaga(fonte="Lever", titulo="(vaga encerrada)", empresa=m[1], url=url, aberta="Encerrada")
        v = _lv(json.loads(corpo), m[1]); v.fonte = "links.txt"; return v
    m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([\w-]{36})", url)
    if m:
        jobs = baixar_json(f"https://api.ashbyhq.com/posting-api/job-board/{m[1]}?includeCompensation=true")["jobs"]
        j = next((x for x in jobs if x["id"] == m[2]), None)
        if not j:
            return Vaga(fonte="Ashby", titulo="(vaga encerrada)", empresa=m[1], url=url, aberta="Encerrada")
        v = _ab(j, m[1]); v.fonte = "links.txt"; return v
    m = re.search(r"apply\.workable\.com/([\w-]+)/j/(\w+)", url)
    if m:
        st, _, corpo = baixar(f"https://apply.workable.com/api/v2/accounts/{m[1]}/jobs/{m[2]}")
        if st != 200:
            return Vaga(fonte="Workable", titulo="(vaga encerrada)", empresa=m[1], url=url, aberta="Encerrada")
        j = json.loads(corpo)
        loc = ", ".join(x.get("country", "") for x in j.get("locations", []))
        return Vaga(fonte="links.txt", titulo=j["title"], empresa=m[1], url=url, local=loc,
                    descricao=html_para_texto(" ".join(j.get(k, "") for k in ("description", "requirements", "benefits"))),
                    publicada=_data(j.get("published")), tipo=j.get("workplace", ""),
                    aberta="Sim" if j.get("state") == "published" else "Encerrada")
    m = re.search(r"linkedin\.com/jobs/view/(?:[^/?]*-)?(\d+)", url)
    if m:
        v = Vaga(fonte="LinkedIn", titulo="", empresa="", url=f"https://www.linkedin.com/jobs/view/{m[1]}/")
        st, _, corpo = baixar(linkedin.DETALHE.format(id=m[1]), navegador=True, tentativas=3, espera=8)
        if st == 200:
            v.titulo = linkedin._g(r'top-card-layout__title[^>]*>(.*?)</h2>', corpo) or "(sem título)"
            v.empresa = linkedin._g(r'topcard__org-name-link[^>]*>(.*?)</a>', corpo)
            v.local = linkedin._g(r'topcard__flavor--bullet[^>]*>(.*?)</span>', corpo)
            v.descricao = linkedin._g(r'show-more-less-html__markup[^>]*>(.*?)</div>', corpo)
            v.aberta = "Encerrada" if "closed-job" in corpo else "Sim"
        else:
            v.titulo, v.aberta = "(LinkedIn bloqueou a leitura)", "Verificar"
        v.fonte = "links.txt"
        return v
    # Qualquer outra página: texto visível + título; status HTTP indica se ainda existe
    st, final, corpo = baixar(url, navegador=True)
    titulo = re.search(r"<title[^>]*>(.*?)</title>", corpo, re.S | re.I)
    aberta = "Encerrada" if st in (404, 410) else ("Sim" if st == 200 else "Verificar")
    if st == 200 and re.search(r'"status"\s*:\s*"(closed|unpublished|canceled)"', corpo):
        aberta = "Encerrada"
    return Vaga(fonte="links.txt", titulo=html_para_texto(titulo[1]).strip() if titulo else url, empresa=up.urlparse(final).netloc,
                url=url, descricao=html_para_texto(corpo)[:15000], aberta=aberta)
