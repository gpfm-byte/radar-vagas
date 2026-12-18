"""Relatórios: planilha (.xlsx), CSV e página HTML por candidato, mais um índice geral."""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import os
import re
import threading
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import linkedin
from .acompanhamento import STATUS

_trava_planilha = threading.Lock()  # o servidor atende pedidos em paralelo
_ILEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _cel(v):
    """Texto de fora vira texto: sem caractere de controle e sem virar fórmula no Excel."""
    if isinstance(v, str):
        v = _ILEGAL.sub("", v)
        if v[:1] in ("=", "+", "-", "@"):
            v = "'" + v
    return v


def _url(u) -> str:
    u = str(u or "")
    return u if re.match(r"https?://", u, re.I) else ""


def _gravar(wb, xlsx: Path) -> None:
    tmp = xlsx.with_name(f".{xlsx.stem}.{os.getpid()}-{threading.get_ident()}.tmp.xlsx")
    wb.save(tmp)
    try:
        os.replace(tmp, xlsx)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise
COLUNAS = [  # (título, chave, largura)
    ("Nota", "nota", 7), ("Vaga", "titulo", 42), ("Empresa", "empresa", 24), ("Local", "local", 22),
    ("Aceita quem mora no país", "aceita_candidato", 12), ("Aberta", "aberta", 10), ("Status", "status", 13), ("Candidatou em", "data_candidatura", 12),
    ("Por quê", "porque", 60), ("Lacunas", "lacunas", 40), ("Salário informado", "salario", 22),
    ("Pedida salarial", "pedida_salarial", 24), ("Base da pedida", "base_pedida", 45),
    ("Currículo recomendado", "curriculo_recomendado", 14),
    ("Fonte", "fonte", 11), ("Publicada", "publicada", 11), ("Link", "url", 40), ("Observações", "obs", 40),
    ("Chave", "chave", 18),
]
E = html.escape


def ler_anteriores(xlsx: Path) -> dict[str, dict]:
    """Status, observações e linhas já marcadas pelo usuário na planilha anterior."""
    if not xlsx.exists():
        return {}
    ws = load_workbook(xlsx)["Vagas"]
    cab = [c.value for c in ws[1]]
    titulos = {t: k for t, k, _ in COLUNAS}
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        d = {titulos[c]: ("" if v is None else v) for c, v in zip(cab, row) if c in titulos}
        if d.get("chave"):
            out[str(d["chave"])] = d
    return out


def montar_linhas(resultados: list[dict], acomp: dict) -> list[dict]:
    """Junta as vagas desta busca com o acompanhamento (status, data, anotações)."""
    regs = acomp.get("vagas", {})
    linhas, vistas = [], set()
    for r in resultados:
        reg = regs.get(r["chave"], {})
        r["status"] = reg.get("status") or "Nova"
        r["data_candidatura"] = reg.get("data_candidatura", "")
        r["obs"] = reg.get("obs", "")
        linhas.append(r)
        vistas.add(r["chave"])
    # Vagas já acompanhadas que não apareceram nesta busca continuam no radar
    for chave, reg in regs.items():
        if chave not in vistas and (reg.get("status") not in (None, "", "Nova") or reg.get("obs")):
            linhas.append({"chave": chave, "titulo": reg.get("titulo", ""), "empresa": reg.get("empresa", ""),
                           "url": reg.get("url", ""), "fonte": reg.get("fonte", ""), "aberta": "Verificar",
                           "status": reg.get("status", "Nova"), "data_candidatura": reg.get("data_candidatura", ""),
                           "obs": reg.get("obs", ""), "nota": "",
                           "porque": "Vaga acompanhada que não apareceu na última busca."})
    ordem = {"Entrevista": 0, "Proposta": 0, "Em processo": 0, "Nova": 1, "Candidatou": 2,
             "Recusada": 4, "Sem interesse": 4}
    linhas.sort(key=lambda l: (ordem.get(l.get("status"), 1) + (3 if l.get("aberta") == "Encerrada"
                               and l.get("status") == "Nova" else 0), -int(l.get("nota") or 0)))
    return linhas


def atualizar_xlsx(xlsx: Path, chave: str, reg: dict) -> bool:
    """Grava status, data e anotação de uma vaga na planilha (chamado pelo servidor). True se gravou."""
    with _trava_planilha:
        if not xlsx.exists():
            return False
        wb = load_workbook(xlsx)
        ws = wb["Vagas"]
        cab = {c.value: i + 1 for i, c in enumerate(ws[1])}
        for r in range(2, ws.max_row + 1):
            if str(ws.cell(r, cab["Chave"]).value) == chave:
                ws.cell(r, cab["Status"]).value = reg.get("status", "Nova")
                ws.cell(r, cab["Candidatou em"]).value = reg.get("data_candidatura", "")
                ws.cell(r, cab["Observações"]).value = _cel(reg.get("obs", ""))
                _gravar(wb, xlsx)
                return True
        return False


def salvar_xlsx(linhas: list[dict], xlsx: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Vagas"
    ws.append([t for t, _, _ in COLUNAS])
    for l in linhas:
        ws.append([_cel(l.get(k, "")) for _, k, _ in COLUNAS])
    cab_fill, cab_font = PatternFill("solid", fgColor="161616"), Font(bold=True, color="FFFFFF")
    for i, (_, k, larg) in enumerate(COLUNAS, start=1):
        c = ws.cell(1, i)
        c.fill, c.font = cab_fill, cab_font
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = larg
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    n = len(linhas) + 1
    col_url = [k for _, k, _ in COLUNAS].index("url") + 1
    for r in range(2, n + 1):
        c = ws.cell(r, col_url)
        if _url(c.value):
            c.hyperlink, c.font = c.value, Font(color="DD4012", underline="single")
    ws.column_dimensions[get_column_letter(len(COLUNAS))].hidden = True
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUNAS))}{n}"
    col_st = get_column_letter([k for _, k, _ in COLUNAS].index("status") + 1)
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUS) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col_st}2:{col_st}{max(n, 500)}")
    for op, valores, cor in (("greaterThanOrEqual", ["80"], "C6EFCE"), ("between", ["70", "79"], "FFE7D6"),
                             ("lessThan", ["50"], "EDEDED")):
        ws.conditional_formatting.add(f"A2:A{n}", CellIsRule(operator=op, formula=valores,
                                                             fill=PatternFill("solid", fgColor=cor)))
    with _trava_planilha:
        _gravar(wb, xlsx)


def salvar_csv(linhas: list[dict], arq: Path) -> None:
    with open(arq, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([t for t, _, _ in COLUNAS[:-1]])
        for l in linhas:
            w.writerow([_cel(l.get(k, "")) for _, k, _ in COLUNAS[:-1]])


CSS = """
body{font-family:"DM Sans",system-ui,sans-serif;background:#FFFEEE;color:#161616;margin:0;padding:28px}
h1{margin:0 0 4px} h2{border-left:6px solid #FF6002;padding-left:10px;margin-top:36px}
.sub,.mut{color:#3F3F3F} .sub{margin-bottom:18px} .mut{font-size:13px}
.cards{display:flex;gap:12px;flex-wrap:wrap} .card{background:#fff;border:1px solid #e6e2cf;border-radius:10px;padding:10px 16px;min-width:110px}
.n{font-size:26px;font-weight:800;color:#FF6002}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.vg{background:#fff;border:1px solid #e6e2cf;border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:6px}
.vg p{margin:0;font-size:14px} .vh{display:flex;gap:12px;align-items:flex-start}
.lk{display:flex;gap:8px;margin-top:auto;flex-wrap:wrap}
.btn{background:#FF6002;color:#fff;text-decoration:none;padding:6px 12px;border-radius:8px;font-weight:600;font-size:13px}
.btn.alt{background:#161616} .ped{color:#1F7A55;font-size:13.5px} .warn{color:#B7791F;font-size:12px;font-weight:600}
.nota{display:inline-block;min-width:34px;text-align:center;border:2px solid;border-radius:999px;font-weight:800;padding:2px 4px;background:#fff}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}
th{background:#161616;color:#fff;text-align:left;padding:7px;position:sticky;top:0;cursor:pointer}
td{padding:6px 7px;border-bottom:1px solid #eee;vertical-align:top} tr:nth-child(even) td{background:#fffbea} td.txt{min-width:220px}
.b{color:#fff;border-radius:10px;padding:2px 8px;font-size:12px;white-space:nowrap} a{color:#DD4012}
.ctl{display:flex;gap:10px;margin:12px 0;flex-wrap:wrap} input,select{padding:6px 8px;border:1px solid #ccc;border-radius:6px;font:inherit}
footer{margin-top:40px;font-size:12px;color:#3F3F3F}
"""
COR_AB = {"Sim": "#1F7A55", "Verificar": "#B7791F", "Encerrada": "#999"}
CSS += """
select.st,input.dt,input.ob{padding:4px 6px;font-size:12.5px;border-radius:6px;border:1px solid #ccc;background:#fff}
input.ob{width:180px} input.dt{width:128px}
tr[data-st="Candidatou"] td,tr[data-st="Em processo"] td{background:#FFF1E8}
tr[data-st="Entrevista"] td,tr[data-st="Proposta"] td{background:#E8F6EE}
tr[data-st="Recusada"] td,tr[data-st="Sem interesse"] td{color:#888}
#aviso{display:none;background:#FFF4D6;border:1px solid #E8C770;padding:10px 14px;border-radius:10px;margin:12px 0}
#toast{position:fixed;bottom:18px;right:18px;background:#161616;color:#fff;padding:8px 14px;border-radius:8px;opacity:0;transition:opacity .3s}
.marcar{background:#161616;color:#fff;border:0;padding:6px 12px;border-radius:8px;font-weight:600;font-size:13px;cursor:pointer}
.marcar.ok{background:#1F7A55}
"""


def _nota(v) -> str:
    if v in ("", None):
        return ""
    n = int(v)
    c = "#1F7A55" if n >= 80 else "#FF6002" if n >= 70 else "#B7791F" if n >= 50 else "#999"
    return f'<span class="nota" style="border-color:{c};color:{c}">{n}</span>'


def _badge(v, cores) -> str:
    return f'<span class="b" style="background:{cores.get(v, "#999")}">{E(str(v))}</span>' if v else ""


def _attrs(l: dict) -> str:
    return " ".join(f'data-{k}="{E(str(l.get(k, "")), quote=True)}"' for k in ("chave", "titulo", "empresa", "url", "fonte"))


def salvar_html(linhas: list[dict], destino: Path, perfil: dict, cfg: dict, curriculos: list[tuple[str, str]],
                fontes_usadas: list[str], slug: str) -> None:
    pais = cfg["busca"]["pais"]
    top = [l for l in linhas if l.get("status") == "Nova" and l.get("aberta") != "Encerrada"
           and int(l.get("nota") or 0) >= 70][:24]
    cards = "".join(
        f'<div class="vg" {_attrs(l)}><div class="vh">{_nota(l.get("nota"))}<div><b>{E(str(l.get("titulo", "")))}</b><br>'
        f'<span class="mut">{E(str(l.get("empresa", "")))} · {E(str(l.get("local", "")))} · {E(str(l.get("fonte", "")))}</span></div></div>'
        f'<p>{E(str(l.get("porque", "")))}</p>'
        + (f'<p class="mut">Lacunas: {E(str(l["lacunas"]))}</p>' if l.get("lacunas") else "")
        + (f'<p class="ped">Salário: {E(str(l["salario"]))}</p>' if l.get("salario") else
           f'<p class="ped">Pedida salarial: <b>{E(str(l.get("pedida_salarial", "")))}</b></p>' if l.get("pedida_salarial") else "")
        + (f'<p class="mut">Enviar currículo em: {E(str(l["curriculo_recomendado"]))}</p>' if l.get("curriculo_recomendado") else "")
        + (f'<span class="warn">Aceita quem mora em {E(pais)}? {E(str(l["aceita_candidato"]))}</span>'
           if l.get("aceita_candidato") in ("incerto", "não") else "")
        + f'<div class="lk"><a class="btn" href="{E(_url(l.get("url")), quote=True)}" target="_blank" rel="noopener">Abrir vaga</a>'
          f'<button class="marcar" type="button">Marcar: me candidatei</button></div></div>'
        for l in top)
    cargos = (perfil.get("cargos_alvo") or perfil.get("termos_busca") or [])[:8]
    buscas = "".join(
        f'<div class="vg"><b>{E(c)}</b><div class="lk">'
        f'<a class="btn" href="{E(linkedin.link_busca(c, pais, True, 7), quote=True)}" target="_blank" rel="noopener">Remoto, 7 dias</a>'
        f'<a class="btn alt" href="{E(linkedin.link_busca(c, pais, True, 7, {"f_AL": "true"}), quote=True)}" target="_blank" rel="noopener">Candidatura simplificada</a>'
        f'</div></div>' for c in cargos)
    cvs = "".join(f'<a class="btn" href="{E(href, quote=True)}" target="_blank">{E(rot)}</a>' for rot, href in curriculos)
    opts_st = lambda atual: "".join(f'<option{" selected" if s == atual else ""}>{E(s)}</option>' for s in STATUS)
    cols = ["Nota", "Vaga", "Empresa", "Local", "Aberta", "Status", "Candidatou em", "Anotações", "Por quê",
            "Pedida / salário", "Fonte", "Link"]
    corpo = "".join(
        f'<tr {_attrs(l)} data-st="{E(str(l.get("status", "Nova")), quote=True)}">'
        f"<td>{_nota(l.get('nota'))}</td><td>{E(str(l.get('titulo', '')))}</td><td>{E(str(l.get('empresa', '')))}</td>"
        f"<td>{E(str(l.get('local', '')))}</td><td>{_badge(l.get('aberta'), COR_AB)}</td>"
        f'<td><select class="st">{opts_st(l.get("status", "Nova"))}</select></td>'
        f'<td><input class="dt" type="date" value="{E(str(l.get("data_candidatura", "")), quote=True)}"></td>'
        f'<td><input class="ob" value="{E(str(l.get("obs", "")), quote=True)}" placeholder="anotação"></td>'
        f"<td class='txt'>{E(str(l.get('porque', '')))}</td><td>{E(str(l.get('salario') or l.get('pedida_salarial') or ''))}</td>"
        f"<td>{E(str(l.get('fonte', '')))}</td>"
        f"<td><a href='{E(_url(l.get('url')), quote=True)}' target='_blank' rel='noopener'>abrir</a></td></tr>"
        for l in linhas)
    creditos = {"Remotive": "https://remotive.com", "Himalayas": "https://himalayas.app", "Jobicy": "https://jobicy.com",
                "LinkedIn": "https://www.linkedin.com/jobs"}
    rodape = " · ".join(f'<a href="{u}" target="_blank" rel="noopener">{n}</a>' for n, u in creditos.items() if n in fontes_usadas)
    hoje = dt.date.today().strftime("%d/%m/%Y")
    novas = sum(1 for l in linhas if l.get("status") == "Nova" and l.get("aberta") != "Encerrada")
    doc = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radar de vagas · {E(perfil.get('nome', ''))}</title><style>{CSS}</style></head><body>
<p class="mut"><a href="../index.html">← todos os candidatos</a></p>
<h1>Radar de vagas · {E(perfil.get('nome', ''))}</h1>
<div class="sub">{E(perfil.get('resumo', ''))}<br>{len(linhas)} vagas · {novas} novas e abertas · busca atualizada em {hoje}</div>
<div id="aviso">Você abriu o arquivo direto do disco: as marcações não ficam salvas. Abra pelo servidor
(<code>servir.bat</code>, endereço http://IP-do-computador:{cfg['servidor']['porta']}) para registrar seu progresso.</div>
<h2>Meu progresso</h2>
<div class="cards" id="prog"></div>
<div class="sub" id="ritmo"></div>
<table id="hist"><thead><tr><th>Quando</th><th>Vaga</th><th>Empresa</th><th>Mudança</th></tr></thead><tbody></tbody></table>
<h2>Currículos e arquivos</h2><div class="lk">{cvs}<a class="btn alt" href="vagas.xlsx" download>Planilha (Excel)</a><a class="btn alt" href="vagas.csv" download>CSV</a></div>
<h2>Melhores apostas ({len(top)})</h2>
<div class="sub">Vagas novas e abertas com nota 70 ou mais. O programa calcula a nota comparando o anúncio com o seu currículo (cargo, área, ferramentas, anos de experiência, idiomas e local) e tira a pedida salarial da tabela salarios.toml. Confira o anúncio antes de usar.</div>
<div class="grid">{cards}</div>
<h2>Buscar no LinkedIn</h2>
<div class="sub">Buscas prontas com os cargos do seu perfil, em {E(pais)}, remoto, últimos 7 dias. Na página, clique em "Ativar alerta" para receber vagas novas por e-mail.</div>
<div class="grid">{buscas}</div>
<h2>Todas as vagas</h2>
<div class="sub">Mude o status, a data ou a anotação de qualquer vaga: o painel grava na hora.</div>
<div class="ctl"><input id="q" placeholder="Buscar vaga, empresa..." size="36"><select id="fst"><option value="">Todos os status</option>{"".join(f"<option>{E(s)}</option>" for s in STATUS)}</select>
<label><input type="checkbox" id="ab" checked> esconder encerradas</label></div>
<table id="t"><thead><tr>{"".join(f"<th>{c}</th>" for c in cols)}</tr></thead><tbody>{corpo}</tbody></table>
<footer>Vagas coletadas de: {rodape or "fontes configuradas"} e sites das empresas. Os links levam ao anúncio original.</footer>
<div id="toast"></div>
<script>
const SLUG={json.dumps(slug)}, API='/api/acompanhamento/'+encodeURIComponent(SLUG), STATUS={json.dumps(STATUS, ensure_ascii=False)};
let dados={{vagas:{{}},historico:[]}}, online=location.protocol.startsWith('http');
const $=s=>document.querySelector(s), t=$('#t');
function toast(m){{const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,1600);}}
function info(el){{return {{titulo:el.dataset.titulo,empresa:el.dataset.empresa,url:el.dataset.url,fonte:el.dataset.fonte}};}}
async function salvar(chave,campos,el){{
  if(!online){{$('#aviso').style.display='block';return;}}
  try{{const r=await fetch(API,{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{chave,...campos,info:info(el)}})}});
    if(!r.ok) throw new Error(await r.text()); dados=await r.json(); aplicar(); toast('Salvo');}}
  catch(e){{toast('Não salvou: '+e.message);}}
}}
function aplicar(){{
  for(const tr of t.tBodies[0].rows){{const reg=dados.vagas[tr.dataset.chave]; if(!reg) continue;
    tr.dataset.st=reg.status||'Nova'; tr.querySelector('.st').value=reg.status||'Nova';
    for(const [c,v] of [['.dt',reg.data_candidatura],['.ob',reg.obs]]){{const el=tr.querySelector(c); if(el!==document.activeElement) el.value=v||'';}}}}
  document.querySelectorAll('.vg[data-chave]').forEach(c=>{{const reg=dados.vagas[c.dataset.chave],b=c.querySelector('.marcar');
    if(b&&reg&&reg.status&&reg.status!=='Nova'){{b.textContent='Status: '+reg.status;b.classList.add('ok');}}}});
  progresso(); filtrar();
}}
function progresso(){{
  const regs=Object.values(dados.vagas), cont={{}}; STATUS.forEach(s=>cont[s]=0);
  regs.forEach(r=>cont[r.status||'Nova']++);
  $('#prog').innerHTML=STATUS.filter(s=>s!=='Nova').map(s=>`<div class="card"><div class="n">${{cont[s]}}</div><div>${{s}}</div></div>`).join('');
  const dias=n=>regs.filter(r=>r.data_candidatura&&(Date.now()-new Date(r.data_candidatura))/864e5<=n).length;
  $('#ritmo').textContent=`Candidaturas nos últimos 7 dias: ${{dias(7)}} · últimos 30 dias: ${{dias(30)}}`;
  const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  $('#hist tbody').innerHTML=dados.historico.slice(-40).reverse().map(h=>`<tr><td>${{esc(h.quando.replace('T',' '))}}</td><td>${{esc(h.vaga)}}</td><td>${{esc(h.empresa)}}</td><td>${{esc(h.de)}} → <b>${{esc(h.para)}}</b></td></tr>`).join('')||'<tr><td colspan="4">Nenhuma mudança registrada ainda.</td></tr>';
}}
function filtrar(){{const s=$('#q').value.toLowerCase(),f=$('#fst').value,ab=$('#ab').checked;
  for(const r of t.tBodies[0].rows){{const ok=r.textContent.toLowerCase().includes(s)&&(!f||r.dataset.st===f)&&(!ab||r.cells[4].textContent!=='Encerrada'||r.dataset.st!=='Nova');r.style.display=ok?'':'none';}}}}
t.addEventListener('change',e=>{{const tr=e.target.closest('tr'); if(!tr) return; const c=tr.dataset.chave;
  if(e.target.classList.contains('st')) salvar(c,{{status:e.target.value}},tr);
  else if(e.target.classList.contains('dt')) salvar(c,{{data_candidatura:e.target.value}},tr);
  else if(e.target.classList.contains('ob')) salvar(c,{{obs:e.target.value}},tr);}});
document.querySelectorAll('.marcar').forEach(b=>b.addEventListener('click',()=>{{const c=b.closest('.vg');salvar(c.dataset.chave,{{status:'Candidatou'}},c);}}));
['#q','#fst','#ab'].forEach(s=>$(s).addEventListener('input',filtrar));
t.tHead.querySelectorAll('th').forEach((th,i)=>th.addEventListener('click',()=>{{const b=t.tBodies[0],rs=[...b.rows],asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';
  const k=r=>{{const el=r.cells[i].querySelector('select,input');const v=(el?el.value:r.cells[i].textContent).trim();return /^\\d+$/.test(v)?v.padStart(4,'0'):v.toLowerCase();}};
  rs.sort((a,b)=>(k(a)>k(b)?1:k(a)<k(b)?-1:0)*(asc?1:-1)).forEach(r=>b.appendChild(r));}}));
if(online) fetch(API).then(r=>r.json()).then(d=>{{dados=d;aplicar();}}).catch(()=>{{}}); else {{$('#aviso').style.display='block';}}
progresso(); filtrar();
</script></body></html>"""
    destino.write_text(doc, encoding="utf-8")


def salvar_indice(saida: Path) -> None:
    itens = []
    for pasta in sorted(p for p in saida.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if (pasta / "index.html").exists():
            nome = pasta.name
            perfil = pasta / "perfil.json"
            if perfil.exists():
                nome = json.loads(perfil.read_text(encoding="utf-8")).get("nome") or nome
            itens.append(f'<div class="vg"><b>{E(nome)}</b><div class="lk"><a class="btn" href="{E(pasta.name)}/index.html">Abrir radar</a></div></div>')
    doc = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radar de vagas</title><style>{CSS}</style></head><body><h1>Radar de vagas</h1>
<div class="sub">Um radar por currículo da pasta curriculos/.</div><div class="grid">{"".join(itens) or "<p>Nenhum radar gerado ainda.</p>"}</div></body></html>"""
    (saida / "index.html").write_text(doc, encoding="utf-8")
