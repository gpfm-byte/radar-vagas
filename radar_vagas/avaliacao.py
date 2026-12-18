"""Nota de compatibilidade calculada por regras, sem IA.

Os critérios seguem os que o Claude usava para avaliar vagas: área e função, anos de experiência pedidos,
ferramentas exigidas que faltam, idiomas, se a vaga aceita quem mora no país e senioridade. Os pesos em PESOS
foram ajustados para reproduzir 18 notas dadas pelo Claude a vagas reais com descrição completa: erro médio de
6 pontos nessas vagas e de 9 pontos em validação cruzada (ver calibracao/calibrar.py).

Faixas da nota: 90+ encaixe quase perfeito; 70-89 boa aposta; 50-69 possível com lacunas; abaixo de 50 pouco provável.
Vaga sem descrição fica limitada a 70, como na avaliação do Claude.
"""
from __future__ import annotations

import re

from .perfil import AREAS, FERRAMENTAS, norm, tem

# Pesos calibrados (ver calibracao/calibrar.py). Positivo soma, negativo tira.
PESOS = {
    "base": 30.0,
    "cargo_exato": 18.0,          # um dos seus cargos aparece inteiro no título
    "cargo_parcial": 18.0,        # parte das palavras de um cargo aparece no título (proporcional)
    "area": 14.0,                 # força da área da vaga dentro das suas áreas (0 a 1)
    "ferramenta_tem": 3.0,        # por ferramenta exigida que você tem (até 4)
    "ferramenta_falta": -3.0,     # por ferramenta exigida que você não tem (até 4)
    "anos_falta": -5.0,           # por ano pedido acima da sua experiência (até 4)
    "idioma_tem": 5.5,            # por idioma exigido que você fala com fluência (até 2)
    "idioma_falta": -12.0,        # por idioma exigido que você não fala bem
    "local_ok": 10.0,             # aceita quem mora no seu país (ou LATAM / mundo)
    "junior": 0.0,                # título indica júnior, associate ou entry level
    "estagio": 4.0,               # vaga de estágio
    "estagio_estudante": 6.0,     # ...e você ainda estuda (se não estuda, tira 15)
}
LIMITE_SEM_DESCRICAO = 70

LOCAL_OK = ["brazil", "brasil", "latam", "latin america", "america latina", "south america", "americas",
            "worldwide", "anywhere", "global", "remote - brazil", "remoto"]
EXP_ANOS = re.compile(r"(\d{1,2})\s*(?:\+|(?:\s*(?:a|to|-|–|ou|or)\s*\d{1,2}))?\s*\+?\s*(?:anos|years|ano|year|anos de|años|yrs)")
NIVEL_FLUENTE = r"(fluen\w*|advanced|avancad\w*|proficien\w*|c1|c2|native|nativ\w*|business|profissional)"
IDIOMA_VARS = {"Inglês": ["ingles", "english"], "Espanhol": ["espanhol", "spanish", "espanol"],
               "Francês": ["frances", "french"], "Alemão": ["alemao", "german"], "Mandarim": ["mandarim", "mandarin", "chines"]}
EN = {"the", "and", "with", "you", "our", "will", "for", "are", "your", "experience", "team"}
PT = {"de", "que", "para", "com", "você", "voce", "uma", "nossa", "experiencia", "vaga", "nos", "atividades"}
ES = {"el", "los", "las", "con", "para", "usted", "una", "nuestro", "experiencia", "trabajo", "del"}


def lingua(texto_norm: str) -> str:
    ws = re.findall(r"[a-z]+", texto_norm[:4000])
    c = {"en": sum(w in EN for w in ws), "pt": sum(w in PT for w in ws), "es": sum(w in ES for w in ws)}
    return max(c, key=c.get) if any(c.values()) else "pt"


def _anos_pedidos(desc: str) -> int:
    pedidos = []
    for m in EXP_ANOS.finditer(desc):
        janela = desc[max(0, m.start() - 80): m.end() + 80]
        antes = desc[max(0, m.start() - 60): m.start()]
        if re.search(r"nice.to.have|diferencia|desejavel|plus|bonus|preferred|preferivel", antes):
            continue
        if "experi" in janela and 0 < int(m[1]) <= 12:
            pedidos.append(int(m[1]))
    return max(pedidos) if pedidos else 0


def _idiomas_exigidos(desc: str, lang: str) -> set[str]:
    out = set()
    for nome, vars_ in IDIOMA_VARS.items():
        for v in vars_:
            if re.search(rf"{NIVEL_FLUENTE}\W+(?:\w+\W+){{0,3}}{v}|{v}\W+(?:\w+\W+){{0,3}}{NIVEL_FLUENTE}", desc):
                out.add(nome)
    if lang == "en":
        out.add("Inglês")
    if lang == "es":
        out.add("Espanhol")
    return out


def _fluente(perfil: dict) -> set[str]:
    return {i.split()[0] for i in perfil.get("idiomas", []) if re.search(r"fluente|nativo|avançado", i)} | {"Português"}


def sinais(v, perfil: dict, pais: str) -> dict:
    """Mede na vaga os critérios da nota. Devolve números (para a nota) e listas (para o texto)."""
    tit, desc = norm(v.titulo), norm(v.descricao)
    texto_vaga = f"{tit} {desc}"
    originais = list(dict.fromkeys((perfil.get("cargos_alvo") or []) + (perfil.get("termos_busca") or [])))
    cargos = [norm(c) for c in originais]
    exato = next((o for o, c in zip(originais, cargos) if c and tem(c, tit)), "")
    parcial = 0.0
    for c in cargos:
        ws = [w for w in c.split() if len(w) > 3]
        if ws:
            parcial = max(parcial, sum(tem(w, tit) for w in ws) / len(ws))
    # Área: quanto a vaga fala das suas áreas (título vale o triplo)
    minhas = set(perfil.get("areas") or [])
    forca = {}
    for nome, sinais_area, _ in AREAS:
        p = 3 * sum(tem(s, tit) for s in sinais_area) + min(4, sum(tem(s, desc) for s in sinais_area))
        if p:
            forca[nome] = p
    total = sum(forca.values()) or 1
    area = sum(p for n, p in forca.items() if n in minhas) / total
    area_vaga = max(forca, key=forca.get) if forca else ""
    # Ferramentas
    # Ferramentas citadas como diferencial não contam como exigência
    exigido = re.sub(r"(nice.to.have|diferencia\w*|desejave\w*|bonus|preferred|a plus|sera um plus)[^\n.]{0,160}", " ", desc)
    pedidas = [n for n, vars_ in FERRAMENTAS if any(tem(x, exigido) for x in vars_)]
    minhas_f = set(perfil.get("ferramentas") or [])
    tem_f = [f for f in pedidas if f in minhas_f]
    falta_f = [f for f in pedidas if f not in minhas_f and f not in ("SaaS", "KPIs", "B2B", "ERP", "CRM", "Pacote Office")]
    # Experiência, idiomas, local, senioridade
    anos_ped = _anos_pedidos(desc)
    anos_falta = max(0.0, anos_ped - float(perfil.get("anos_experiencia") or 0))
    lang = lingua(texto_vaga)
    exigidos = _idiomas_exigidos(desc, lang)
    fluente = _fluente(perfil)
    idioma_tem = sorted(i for i in exigidos if i in fluente)
    idioma_falta = sorted(i for i in exigidos if i not in fluente)
    loc = norm(v.local)
    local_ok = (not loc) or any(x in loc for x in LOCAL_OK + [norm(pais)])
    junior = bool(re.search(r"\b(junior|jr|entry|associate|trainee|assistente|assistant)\b", tit))
    estagio = bool(re.search(r"\b(estagio|estagiari\w*|intern|internship)\b", tit))
    estudante = perfil.get("nivel") == "estágio" or bool(perfil.get("estudante"))
    return {"exato": exato, "parcial": parcial, "area": area, "area_vaga": area_vaga, "tem_f": tem_f, "falta_f": falta_f,
            "anos_ped": anos_ped, "anos_falta": anos_falta, "idioma_tem": idioma_tem, "idioma_falta": idioma_falta,
            "local_ok": local_ok, "junior": junior, "estagio": estagio, "estudante": estudante, "lang": lang,
            "sem_desc": len(desc) < 200}


def nota(s: dict, pesos: dict = PESOS) -> int:
    p = pesos
    n = p["base"]
    n += p["cargo_exato"] if s["exato"] else p["cargo_parcial"] * s["parcial"]
    n += p["area"] * s["area"]
    n += p["ferramenta_tem"] * min(4, len(s["tem_f"])) + p["ferramenta_falta"] * min(4, len(s["falta_f"]))
    n += p["anos_falta"] * min(4.0, s["anos_falta"])
    n += p["idioma_tem"] * min(2, len(s["idioma_tem"])) + p["idioma_falta"] * len(s["idioma_falta"])
    n += p["local_ok"] if s["local_ok"] else 0
    n += p["junior"] if s["junior"] else 0
    if s["estagio"]:
        n += p["estagio"] + (p["estagio_estudante"] if s["estudante"] else -15)
    n = max(0, min(100, round(n)))
    return min(n, LIMITE_SEM_DESCRICAO) if s["sem_desc"] else n


def explicar(s: dict) -> tuple[str, str]:
    """Frase do 'por quê' e das lacunas, a partir dos sinais."""
    partes = []
    if s["exato"]:
        partes.append(f"cargo bate com \"{s['exato']}\"")
    elif s["parcial"] >= 0.5:
        partes.append("cargo parecido com os seus")
    if s["area_vaga"]:
        partes.append(f"área: {s['area_vaga'].lower()}" + (" (sua)" if s["area"] >= 0.5 else " (fora das suas)"))
    if s["tem_f"]:
        partes.append("pede " + ", ".join(s["tem_f"][:4]) + ", que você tem")
    if s["idioma_tem"]:
        partes.append("usa " + " e ".join(i.lower() for i in s["idioma_tem"]))
    if s["sem_desc"]:
        partes.append("sem descrição: nota só pelo título (máximo 70)")
    lac = []
    if s["falta_f"]:
        lac.append("ferramentas que o CV não cita: " + ", ".join(s["falta_f"][:5]))
    if s["anos_falta"]:
        lac.append(f"pede {s['anos_ped']} anos de experiência")
    if s["idioma_falta"]:
        lac.append("pede " + " e ".join(i.lower() for i in s["idioma_falta"]) + " fluente")
    if not s["local_ok"]:
        lac.append("local pode não aceitar quem mora no seu país")
    frase = "; ".join(partes)
    porque = frase[:1].upper() + frase[1:] + "." if partes else "Poucos pontos em comum com o perfil."
    return porque, "; ".join(lac)


def aceita(s: dict, local: str) -> str:
    if not local.strip():
        return "incerto"
    return "sim" if s["local_ok"] else "incerto"


def curriculo_para(s: dict, versoes: list[tuple[str, str]]) -> str:
    """versoes: [(nome do arquivo, idioma)]. Escolhe pela língua do anúncio."""
    alvo = {"en": "Inglês", "es": "Espanhol"}.get(s["lang"], "Português")
    for nome, idioma in versoes:
        if idioma == alvo:
            return f"{idioma} ({nome})"
    return f"{versoes[0][1]} ({versoes[0][0]})" if versoes else ""
