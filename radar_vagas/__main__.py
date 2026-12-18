"""Radar de Vagas.

Uso:
  python -m radar_vagas analisar [--curriculo NOME] [--sem-ia]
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
from . import config, curriculo, filtro, fontes, linkedin, relatorio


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


def analisar(cfg: dict, cand: curriculo.Candidato, sem_ia: bool) -> None:
    pasta = config.SAIDA / cand.slug
    pasta.mkdir(parents=True, exist_ok=True)
    log(f"\n=== {cand.slug} ({', '.join(p.name for p in cand.arquivos)}) ===")
    usar_ia = cfg["ia"]["usar_ia"] and not sem_ia
    cli = None

    # 1. Perfil
    arq_perfil = pasta / "perfil.json"
    perfil = json.loads(arq_perfil.read_text(encoding="utf-8")) if arq_perfil.exists() else {}
    if usar_ia and perfil.get("_assinatura") != cand.assinatura:
        from . import ia
        cli = ia.cliente()
        log("1. Lendo o currículo com o Claude...")
        perfil = ia.extrair_perfil(cli, cfg, cand).model_dump()
        perfil["_assinatura"] = cand.assinatura
        arq_perfil.write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
    elif not perfil:
        perfil = {"nome": cand.slug, "resumo": "", "termos_busca": [], "cargos_alvo": [], "ferramentas": []}
    termos = list(dict.fromkeys((perfil.get("termos_busca") or []) + cfg["busca"]["termos_extras"]))
    termos = termos[: cfg["busca"]["max_termos"]]
    if not termos:
        log("Sem termos de busca. No modo sem IA, preencha busca.termos_extras em config.toml.")
        return
    log(f"   Perfil: {perfil.get('nome')} · termos: {', '.join(termos)}")

    # 2. Coleta e filtro
    log("2. Buscando vagas...")
    vagas, usadas = coletar(cfg, termos)
    vagas = filtro.filtrar(filtro.deduplicar(vagas), cfg, log)
    ferramentas = perfil.get("ferramentas") or []
    for v in vagas:
        v._pre = filtro.pre_nota(v, termos + (perfil.get("cargos_alvo") or []), ferramentas, cfg["busca"]["pais"])
    vagas.sort(key=lambda v: (v.fonte == "links.txt", v._pre), reverse=True)
    if cfg["fontes"]["linkedin"]:
        linkedin.completar_descricoes(vagas, cfg["fontes"]["linkedin_descricoes"], log)

    # 3. Avaliação
    cache_arq = pasta / "avaliacoes.json"
    try:
        cache = json.loads(cache_arq.read_text(encoding="utf-8")) if cache_arq.exists() else {}
    except ValueError:
        cache = {}
    assin = perfil.get("_assinatura", "")
    com_desc = {v.chave for v in vagas if v.descricao}
    # Reavalia quem foi avaliada só pelo título e agora tem descrição
    avaliacoes = {k: a for k, a in cache.items()
                  if a.get("_perfil") == assin and (a.get("_tinha_descricao", True) or k not in com_desc)}
    if usar_ia:
        from . import ia
        cli = cli or ia.cliente()
        limite = cfg["ia"]["max_vagas_analisadas"]
        pendentes = [v for v in vagas if v.chave not in avaliacoes and v.aberta != "Encerrada"][:limite]
        log(f"3. Avaliando {len(pendentes)} vagas novas com o Claude ({len(avaliacoes)} já avaliadas antes)...")
        versoes = [f"{p.name} ({curriculo.idioma_provavel(p)})" for p in cand.arquivos]

        def guardar_lote(novas: dict) -> None:  # cada lote pago vai para o disco na hora
            for k, a in novas.items():
                a["_perfil"], a["_tinha_descricao"] = assin, k in com_desc
            avaliacoes.update(novas)
            cache.update(novas)
            tmp = cache_arq.with_suffix(".tmp")
            tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(cache_arq)

        try:
            ia.avaliar(cli, cfg, perfil_obj(perfil), versoes, pendentes, log, ao_terminar_lote=guardar_lote)
        except ia.ErroIA as e:
            log(f"   IA indisponível: {e}\n   As vagas sem avaliação ficam com a nota por palavra-chave.")
    else:
        log("3. Modo sem IA: nota por palavra-chave.")

    campos_ia = ("nota", "porque", "lacunas", "aceita_candidato", "pedida_salarial", "base_pedida",
                 "curriculo_recomendado")
    resultados = []
    for v in vagas:
        d = v.para_dict()
        a = avaliacoes.get(v.chave)
        if a:
            d.update({k: a.get(k, "") for k in campos_ia})
            d["salario"] = d["salario"] or a.get("salario_informado", "")
            d["origem_nota"] = "IA"
        else:
            d["nota"], d["origem_nota"] = v._pre, "palavra-chave"
            d["porque"] = "Nota por palavra-chave (sem avaliação da IA)."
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


def perfil_obj(perfil: dict):
    from .modelos import Perfil
    return Perfil(**{k: v for k, v in perfil.items() if not k.startswith("_")})


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="radar_vagas", description="Radar de vagas guiado pelo currículo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analisar", help="busca e avalia vagas para cada currículo")
    a.add_argument("--curriculo", help="só este candidato (nome da pasta ou do arquivo)")
    a.add_argument("--sem-ia", action="store_true", help="não usa o Claude (gratuito, menos preciso)")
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
        try:
            analisar(cfg, c, args.sem_ia)
        except Exception as e:
            from . import ia
            if isinstance(e, ia.ErroIA):
                print(f"Erro na IA: {e}")
                return 2
            raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
