"""Radar de Vagas.

Uso:
  python -m radar_vagas analisar [--curriculo NOME]
  python -m radar_vagas servir
  python -m radar_vagas candidatos
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from urllib.parse import quote

from . import acompanhamento as acomp
from . import avaliacao, config, curriculo, filtro, fontes, linkedin, relatorio, salario
from . import perfil as perfil_mod


def log(msg: str) -> None:
    print(msg, flush=True)


def coletar(cfg: dict, termos: list[str]) -> tuple[list, list[str]]:
    f, b = cfg["fontes"], cfg["busca"]
    vagas, usadas = [], []

    def tentar(nome, func, *args):
        try:
            res = func(*args)
            vagas.extend(res)
            if res and nome not in usadas:
                usadas.append(nome)
            return res
        except Exception as e:  # uma fonte fora do ar não derruba a execução
            log(f"  {nome}: falhou ({e})")
            return []

    if f["linkedin"]:
        tentar("LinkedIn", linkedin.buscar, termos, b["pais"], f["linkedin_somente_remoto"], min(b["dias_max"], 30), log)
    if f["remotive"]:
        tentar("Remotive", fontes.remotive, termos)
    if f["jobicy"]:
        tentar("Jobicy", fontes.jobicy, termos)
    for termo in termos:
        if f["himalayas"]:
            tentar("Himalayas", fontes.himalayas, termo, b["pais"])
    for nome, func in (("greenhouse", fontes.greenhouse), ("lever", fontes.lever), ("ashby", fontes.ashby)):
        for quadro in f[nome]:
            tentar(nome.capitalize(), func, quadro)
    if f["links_manuais"]:
        tentar("links.txt", fontes.links_manuais, log)
    por_fonte = {}
    for v in vagas:
        por_fonte[v.fonte] = por_fonte.get(v.fonte, 0) + 1
    log("  Coletadas: " + ", ".join(f"{k} {n}" for k, n in por_fonte.items()))
    return vagas, usadas


def analisar(cfg: dict, cand: curriculo.Candidato) -> None:
    pasta = config.SAIDA / cand.slug
    pasta.mkdir(parents=True, exist_ok=True)
    log(f"\n=== {cand.slug} ({', '.join(p.name for p in cand.arquivos)}) ===")

    # 1. Perfil, lido do currículo por regras
    log("1. Lendo o currículo...")
    perfil = perfil_mod.extrair(cand, cfg)
    (pasta / "perfil.json").write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
    termos = perfil["termos_busca"][: cfg["busca"]["max_termos"]]
    if not termos:
        log("   Não achei a área do currículo. Escreva os cargos que você quer em busca.termos_extras no config.toml.")
        return
    log(f"   {perfil['nome']} · {perfil['resumo']}")
    log(f"   Idiomas: {', '.join(perfil['idiomas']) or '-'} · Ferramentas: {', '.join(perfil['ferramentas']) or '-'}")
    log(f"   Termos de busca: {', '.join(termos)}")

    # 2. Coleta e filtro
    log("2. Buscando vagas nos portais...")
    vagas, usadas = coletar(cfg, termos)
    vagas = filtro.filtrar(filtro.deduplicar(vagas), cfg, log)
    pais = cfg["busca"]["pais"]
    # Nota prévia (só título e local) decide de quais vagas do LinkedIn vale buscar a descrição completa
    for v in vagas:
        v._pre = avaliacao.nota(avaliacao.sinais(v, perfil, pais))
    vagas.sort(key=lambda v: (v.fonte == "links.txt", v._pre), reverse=True)
    if cfg["fontes"]["linkedin"]:
        linkedin.completar_descricoes(vagas, cfg["fontes"]["linkedin_descricoes"], log)

    # 3. Nota e pedida salarial
    log("3. Calculando nota e pedida salarial...")
    versoes = [(p.name, curriculo.idioma_provavel(p)) for p in cand.arquivos]
    pos = float(cfg["salario"]["posicao_na_faixa"])
    resultados = []
    for v in vagas:
        s = avaliacao.sinais(v, perfil, pais)
        d = v.para_dict()
        d["nota"] = avaliacao.nota(s)
        d["porque"], d["lacunas"] = avaliacao.explicar(s)
        d["aceita_candidato"] = avaliacao.aceita(s, v.local)
        d["curriculo_recomendado"] = avaliacao.curriculo_para(s, versoes)
        d["pedida_salarial"], d["base_pedida"] = salario.pedida(v, s, pos)
        resultados.append(d)

    # 4. Relatório (o que foi mudado direto no Excel entra no acompanhamento antes)
    xlsx = pasta / "vagas.xlsx"
    if xlsx.exists():
        try:
            n = acomp.importar_da_planilha(pasta, relatorio.ler_anteriores(xlsx))
            if n:
                log(f"   {n} mudanças feitas na planilha entraram no acompanhamento")
        except Exception as e:
            log(f"   Não li a planilha anterior ({e}); o acompanhamento.json continua valendo")
    linhas = relatorio.montar_linhas(resultados, acomp.carregar(pasta))
    destino_cv = pasta / "curriculos"
    destino_cv.mkdir(exist_ok=True)
    cvs = []
    for p in cand.arquivos:
        try:
            shutil.copy2(p, destino_cv / p.name)
        except PermissionError:
            log(f"   Não copiei {p.name} (arquivo aberto em outro programa); o painel usa a cópia anterior")
        cvs.append((f"{curriculo.idioma_provavel(p)} ({p.suffix[1:].upper()})", "curriculos/" + quote(p.name)))
    relatorio.salvar_html(linhas, pasta / "index.html", perfil, cfg, cvs, usadas, cand.slug)
    relatorio.salvar_indice(config.SAIDA)
    try:
        relatorio.salvar_xlsx(linhas, xlsx)
        acomp.marcar_planilha(pasta, {l["chave"]: l for l in linhas if l.get("chave")})
    except PermissionError:
        log("   A planilha está aberta no Excel; feche e rode de novo para atualizá-la.")
    try:
        relatorio.salvar_csv(linhas, pasta / "vagas.csv")
    except PermissionError:
        log("   O CSV está aberto em outro programa; feche e rode de novo para atualizá-lo.")
    boas = sum(1 for l in linhas if int(l.get("nota") or 0) >= 70 and l.get("status") == "Nova")
    log(f"4. Pronto: {len(linhas)} vagas, {boas} com nota 70+. Abra saida/{cand.slug}/index.html "
        f"ou rode `servir` para usar o painel.")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="radar_vagas", description="Radar de vagas guiado pelo currículo (sem IA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analisar", help="busca e avalia vagas para cada currículo")
    a.add_argument("--curriculo", help="só este candidato (nome da pasta ou do arquivo)")
    sub.add_parser("servir", help="abre o painel na rede local")
    sub.add_parser("candidatos", help="lista os currículos encontrados")
    args = ap.parse_args(argv)
    cfg = config.carregar()

    if args.cmd == "servir":
        from .servidor import servir
        servir(int(cfg["servidor"]["porta"]), bool(cfg["servidor"]["rede_local"]))
        return 0
    cands = curriculo.listar()
    if args.cmd == "candidatos":
        for c in cands:
            print(f"{c.slug}: {', '.join(p.name for p in c.arquivos)}")
        return 0
    if args.curriculo:
        alvo = curriculo.slugify(args.curriculo)
        cands = [c for c in cands if c.slug == alvo]
    if not cands:
        print("Nenhum currículo encontrado. Coloque o arquivo (PDF, DOCX ou TXT) em curriculos/ "
              "ou numa subpasta com o nome da pessoa.")
        return 1
    for c in cands:
        analisar(cfg, c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
