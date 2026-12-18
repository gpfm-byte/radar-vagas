"""Perfil do candidato extraído do currículo por regras, sem IA.

O que sai daqui: nome, nível, anos de experiência, cidade, idiomas, ferramentas, áreas e termos de busca.
Os dicionários abaixo podem crescer à vontade: cada entrada nova melhora a detecção.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

from .curriculo import Candidato, texto


def norm(t: str) -> str:
    """Minúsculas, sem acento e com espaços simples, para comparar textos."""
    t = re.sub(r"[‐-―−]", "-", t or "")  # travessões viram hífen antes de tirar acentos ("1–3 anos" não vira "13")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t)


def tem(termo: str, texto_norm: str) -> bool:
    """O termo aparece como palavra inteira no texto (já normalizado)?"""
    return re.search(r"(?<![a-z0-9])" + re.escape(norm(termo)) + r"(?![a-z0-9])", texto_norm) is not None


# Ferramentas e competências técnicas: (nome exibido, variações procuradas no texto)
FERRAMENTAS = [
    ("Excel", ["excel"]), ("Power BI", ["power bi", "powerbi"]), ("Tableau", ["tableau"]),
    ("Looker", ["looker", "looker studio", "data studio"]), ("Google Sheets", ["google sheets", "planilhas google"]),
    ("SQL", ["sql", "mysql", "postgresql", "postgres", "sql server"]), ("Python", ["python", "pandas"]), ("R", ["linguagem r", "rstudio"]),
    ("VBA", ["vba", "macros"]), ("Power Automate", ["power automate"]), ("Pacote Office", ["pacote office", "microsoft office", "ms office", "office 365"]),
    ("PowerPoint", ["powerpoint", "power point"]), ("Google Analytics", ["google analytics"]), ("Metabase", ["metabase"]),
    ("SAP", ["sap"]), ("TOTVS", ["totvs", "protheus"]), ("ERP", ["erp"]), ("CRM", ["crm"]), ("WMS", ["wms"]), ("TMS", ["tms"]),
    ("Salesforce", ["salesforce"]), ("HubSpot", ["hubspot"]), ("Pipedrive", ["pipedrive"]), ("Zendesk", ["zendesk"]),
    ("Freshdesk", ["freshdesk"]), ("Intercom", ["intercom"]), ("Jira", ["jira"]), ("Trello", ["trello"]), ("Asana", ["asana"]),
    ("Notion", ["notion"]), ("Airtable", ["airtable"]), ("Zapier", ["zapier"]), ("Shopify", ["shopify"]), ("SaaS", ["saas"]),
    ("KPIs", ["kpi", "kpis", "indicadores de desempenho"]), ("Scrum", ["scrum"]), ("Kanban", ["kanban"]), ("Lean", ["lean", "six sigma"]),
    ("Figma", ["figma"]), ("Canva", ["canva"]), ("Git", ["git", "github", "gitlab"]), ("JavaScript", ["javascript"]),
    ("TypeScript", ["typescript"]), ("React", ["react"]), ("Node.js", ["node.js", "nodejs"]), ("Java", ["java"]),
    ("C#", ["c#", ".net"]), ("PHP", ["php"]), ("Django", ["django"]), ("HTML/CSS", ["html", "css"]), ("Linux", ["linux"]),
    ("AWS", ["aws", "amazon web services"]), ("Azure", ["azure"]), ("Google Cloud", ["gcp", "google cloud"]), ("Docker", ["docker"]),
    ("Gestão de estoque", ["gestao de estoque", "controle de estoque", "inventory management", "inventario"]),
    ("Supply chain", ["supply chain", "cadeia de suprimentos"]), ("B2B", ["b2b"]),
]

# Áreas: (nome, palavras que indicam a área no currículo, termos de busca em português e inglês)
AREAS = [
    ("Dados", ["analise de dados", "analista de dados", "data analyst", "data analysis", "power bi", "dashboard", "dashboards",
               "business intelligence", "tableau", "sql", "relatorios", "indicadores", "kpi", "kpis"],
     ["analista de dados", "data analyst", "analista de BI"]),
    ("Operações", ["operacoes", "operations", "operacional", "processos", "escala operacional"],
     ["analista de operações", "operations analyst"]),
    ("Logística", ["logistica", "logistics", "estoque", "armazem", "warehouse", "inventory", "dispatcher", "dispatch",
                   "supply chain", "pedidos", "entregas", "expedicao"],
     ["analista de logística", "logistics coordinator", "supply chain analyst"]),
    ("Implantação e suporte de software", ["saas", "implantacao", "implantou", "onboarding", "implementation",
                                           "suporte tecnico", "technical support", "tech support", "support specialist",
                                           "analista de suporte", "plataforma", "plataformas"],
     ["implementation specialist", "onboarding specialist", "analista de suporte"]),
    ("Atendimento e sucesso do cliente", ["atendimento", "customer success", "customer service", "customer support",
                                         "clientes internacionais", "account manager"],
     ["customer success", "analista de customer success"]),
    ("Vendas", ["vendas", "sales", "comercial", "prospeccao", "sdr", "bdr", "inside sales"],
     ["SDR", "inside sales", "executivo de vendas"]),
    ("Marketing", ["marketing", "seo", "midias sociais", "social media", "conteudo", "campanhas", "copywriting", "trafego pago"],
     ["analista de marketing", "marketing analyst"]),
    ("Finanças", ["financeiro", "financas", "contabilidade", "contabil", "fp&a", "controladoria", "faturamento", "contas a pagar"],
     ["analista financeiro", "financial analyst"]),
    ("Recursos humanos", ["recursos humanos", "recrutamento", "recruiting", "talent acquisition", "departamento pessoal"],
     ["analista de RH", "recruiter"]),
    ("Desenvolvimento de software", ["desenvolvedor", "developer", "programacao", "javascript", "react", "backend",
                                     "frontend", "software engineer", "full stack"],
     ["desenvolvedor júnior", "junior software engineer"]),
    ("Qualidade de software", ["quality assurance", "testes de software", "test automation", "analista de testes"],
     ["analista de QA", "QA analyst"]),
    ("Produto", ["product manager", "product owner", "gestao de produto", "roadmap"],
     ["product owner", "product analyst"]),
    ("Projetos", ["gestao de projetos", "project manager", "pmo", "metodologias ageis", "scrum master"],
     ["analista de projetos", "project coordinator"]),
    ("Design", ["ux", "ui design", "figma", "design de interface", "product design"],
     ["UX designer", "UI designer"]),
    ("Administrativo", ["administrativo", "assistente administrativo", "backoffice", "rotinas administrativas"],
     ["assistente administrativo", "analista administrativo"]),
    ("Compras", ["compras", "procurement", "fornecedores", "suprimentos"],
     ["comprador", "procurement analyst"]),
    ("Terceiro setor", ["terceiro setor", "ong", "impacto social", "nonprofit", "non-profit"],
     ["analista de projetos sociais", "nonprofit program coordinator"]),
]

IDIOMAS = [("Inglês", ["ingles", "english"]), ("Espanhol", ["espanhol", "spanish", "espanol"]),
           ("Francês", ["frances", "french"]), ("Alemão", ["alemao", "german"]), ("Italiano", ["italiano", "italian"]),
           ("Mandarim", ["mandarim", "mandarin", "chines", "chinese"]), ("Japonês", ["japones", "japanese"])]
NIVEIS_IDIOMA = [("nativo", ["nativo", "native", "lingua materna"]), ("fluente", ["fluente", "fluent", "fluencia", "c1", "c2"]),
                 ("avançado", ["avancado", "advanced"]), ("intermediário", ["intermediario", "intermediate", "b1", "b2"]),
                 ("básico", ["basico", "basic", "a1", "a2", "hsk 1"])]
UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()

TITULOS_EXP = r"(experiencia profissional|experiencia|experience|work experience|professional experience|experiencia laboral)"
TITULOS_FIM = (r"(formacao academica|formacao|educacao|education|habilidades|skills|competencias|idiomas|languages|"
               r"projetos|projects|cursos|certificacoes|certifications)")
ANO_ATUAL = dt.date.today().year


def _secao_experiencia(linhas_norm: list[str]) -> list[str]:
    dentro, out = False, []
    for l in linhas_norm:
        cab = l.strip(" :•-|")
        if re.fullmatch(TITULOS_EXP, cab):
            dentro = True
            continue
        if dentro and re.fullmatch(TITULOS_FIM, cab):
            break
        if dentro:
            out.append(l)
    return out


def _anos_experiencia(exp: list[str]) -> float:
    periodos = []
    for l in exp:
        for a, b in re.findall(r"((?:19|20)\d\d)\s*(?:a|-|–|—|to|ate|até|hasta)\s*((?:19|20)\d\d|atual|presente|present|hoje|current|actualidad)", l):
            ini = int(a)
            fim = int(b) if b[:2] in ("19", "20") else ANO_ATUAL
            if ini <= fim <= ANO_ATUAL + 1:
                periodos.append((ini, max(fim, ini + 0.5)))
    periodos.sort()
    total, atual = 0.0, None
    for ini, fim in periodos:  # junta períodos que se sobrepõem
        if atual and ini <= atual[1]:
            atual = (atual[0], max(atual[1], fim))
        else:
            if atual:
                total += atual[1] - atual[0]
            atual = (ini, fim)
    if atual:
        total += atual[1] - atual[0]
    return round(total, 1)


def _nome(linhas: list[str]) -> str:
    for l in linhas[:6]:
        l = l.strip()
        if 2 <= len(l.split()) <= 5 and not re.search(r"[\d@/:|]", l) and l.upper() != l or (l.istitle() and len(l.split()) >= 2):
            return l
    return ""


def _cidade(txt: str) -> str:
    m = re.search(r"([A-ZÀ-Ý][a-zà-ÿ]+(?:\s(?:d[aeo]s?\s)?[A-ZÀ-Ý][a-zà-ÿ]+)*)\s*[,\-–/]\s*(" + "|".join(UFS) + r")\b", txt)
    return f"{m[1]}, {m[2]}" if m else ""


def _idiomas(linhas_norm: list[str]) -> list[str]:
    out = {}
    for l in linhas_norm:
        for parte in re.split(r"[|;,•]", l):
            for nome, vars_ in IDIOMAS:
                if any(tem(v, parte) for v in vars_):
                    nivel = next((n for n, ws in NIVEIS_IDIOMA if any(tem(w, parte) for w in ws)), "")
                    if nivel or nome not in out:
                        out[nome] = f"{nome} {nivel}".strip()
    return list(out.values())


def extrair(cand: Candidato, cfg: dict) -> dict:
    """Monta o perfil a partir de todas as versões do currículo (a principal manda no nome e nos anos)."""
    bruto = texto(cand.principal)
    linhas = [l for l in bruto.splitlines() if l.strip()]
    linhas_norm = [norm(l) for l in linhas]
    todo = norm(" \n".join([bruto] + [texto(p) for p in cand.arquivos if p != cand.principal]))
    todo = re.sub(r"(?:https?://|www\.)\S+|\S+@\S+", " ", todo)  # links e e-mails não contam como ferramenta
    exp = _secao_experiencia(linhas_norm)
    exp_txt = " ".join(exp)

    ferramentas = [nome for nome, vars_ in FERRAMENTAS if any(tem(v, todo) for v in vars_)]
    ferramentas += [f for f in cfg["perfil"]["ferramentas_extras"] if f not in ferramentas]

    pontos = []
    for nome, sinais, termos in AREAS:
        p = sum(tem(s, todo) for s in sinais) + sum(tem(s, exp_txt) for s in sinais)  # experiência conta em dobro
        if p >= 2:
            pontos.append((p, nome, termos))
    pontos.sort(key=lambda x: -x[0])
    areas = [n for _, n, _ in pontos[:4]]

    anos = cfg["perfil"]["anos_experiencia"]
    anos = float(anos) if isinstance(anos, (int, float)) and anos >= 0 else _anos_experiencia(exp)
    estagio = any(tem(w, exp_txt) for w in ("estagio", "estagiario", "estagiaria", "intern", "internship"))
    nivel = "estágio" if estagio and anos < 1.5 else "júnior" if anos < 3 else "pleno" if anos < 6 else "sênior"

    # Termos: primeiro os do config, depois os das áreas mais fortes, alternando português e inglês
    termos = list(cfg["busca"]["termos_extras"])
    for _, _, ts in pontos[:4]:
        termos += ts[:2]
    termos = list(dict.fromkeys(t for t in termos if t))
    cargos = list(dict.fromkeys(list(cfg["busca"]["termos_extras"]) + [t for _, _, ts in pontos[:4] for t in ts]))

    estudante = any(tem(w, todo) for w in ("estudante", "cursando", "graduando", "graduanda", "student", "undergraduate",
                                           "estudiante")) or bool(re.search(rf"(?:19|20)\d\d\s*(?:a|-|–)\s*(20\d\d)", todo)
                                                                  and any(int(y) > ANO_ATUAL for y in re.findall(r"(?:a|-|–)\s*(20\d\d)", todo)))
    resumo = (f"Nível {nivel}, cerca de {anos:g} anos de experiência"
              + (f" em {', '.join(areas[:3]).lower()}" if areas else "") + ".")
    return {"nome": _nome(linhas) or cand.slug, "resumo": resumo, "nivel": nivel, "anos_experiencia": anos,
            "localizacao": _cidade(bruto), "idiomas": _idiomas(linhas_norm), "ferramentas": ferramentas,
            "areas": areas, "estudante": estudante, "cargos_alvo": cargos, "termos_busca": termos, "_assinatura": cand.assinatura}
