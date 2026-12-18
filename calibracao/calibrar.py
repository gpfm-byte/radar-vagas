"""Ajusta os pesos da nota (radar_vagas/avaliacao.py) a notas de referência.

Uso:  python calibracao/calibrar.py dados.json [pasta-ou-arquivo-do-curriculo]
dados.json: lista de {"titulo","empresa","url","local","descricao","nota"} com a nota de referência
(por exemplo, dada pelo Claude ou por você). O script mostra o erro médio antes e depois, o erro em
validação cruzada (deixando uma vaga de fora por vez) e os pesos novos para colar em PESOS.
Os dados de calibração têm informação pessoal: guarde em saida/, que fica fora do Git.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from radar_vagas import avaliacao, config, curriculo, perfil  # noqa: E402
from radar_vagas.modelos import Vaga  # noqa: E402

SINAL = {k: (1 if v > 0 else -1 if v < 0 else 0) for k, v in avaliacao.PESOS.items()}
SINAL["base"] = SINAL["estagio"] = 0  # livres


def erro(pesos, amostras):
    return sum(abs(avaliacao.nota(s, pesos) - n) for s, n in amostras) / len(amostras)


def ajustar(amostras, inicio, voltas=60, semente=1):
    rnd = random.Random(semente)
    p = dict(inicio)
    melhor = erro(p, amostras)
    passo = 4.0
    for _ in range(voltas):
        for k in rnd.sample(list(p), len(p)):
            for d in (passo, -passo):
                q = dict(p)
                q[k] = p[k] + d
                if SINAL[k] > 0 and q[k] < 0 or SINAL[k] < 0 and q[k] > 0:
                    continue
                # pequena penalidade por se afastar dos pesos de partida (evita decorar as amostras)
                e = erro(q, amostras) + 0.01 * sum(abs(q[x] - inicio[x]) for x in q)
                if e < melhor:
                    p, melhor = q, e
        passo = max(0.5, passo * 0.93)
    return p


def main():
    dados = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    cfg = config.carregar()
    cands = curriculo.listar()
    if len(sys.argv) > 2:
        alvo = curriculo.slugify(Path(sys.argv[2]).stem if Path(sys.argv[2]).is_file() else Path(sys.argv[2]).name)
        cands = [c for c in cands if c.slug == alvo] or cands
    pf = perfil.extrair(cands[0], cfg)
    amostras = []
    dados = [d for d in dados if len(d.get("descricao", "")) >= 200]  # nota de referência veio do anúncio completo
    for d in dados:
        v = Vaga(fonte="ref", titulo=d["titulo"], empresa=d.get("empresa", ""), url=d.get("url", ""),
                 local=d.get("local", ""), descricao=d.get("descricao", ""))
        amostras.append((avaliacao.sinais(v, pf, cfg["busca"]["pais"]), int(d["nota"])))
    print(f"{len(amostras)} vagas · erro médio com os pesos atuais: {erro(avaliacao.PESOS, amostras):.1f} pontos")
    novos = ajustar(amostras, avaliacao.PESOS)
    print(f"erro médio com os pesos ajustados: {erro(novos, amostras):.1f} pontos")
    loo = []
    for i in range(len(amostras)):
        treino = amostras[:i] + amostras[i + 1:]
        p = ajustar(treino, avaliacao.PESOS, voltas=30)
        s, n = amostras[i]
        loo.append(abs(avaliacao.nota(s, p) - n))
    print(f"erro em validação cruzada (vaga fora do ajuste): {sum(loo) / len(loo):.1f} pontos")
    print("\nPESOS = {")
    for k, v in novos.items():
        print(f'    "{k}": {v:.1f},')
    print("}\n\nReferência x calculada:")
    for (s, n), d in sorted(zip(amostras, dados), key=lambda x: -x[0][1]):
        print(f"  {n:>3} {avaliacao.nota(s, novos):>3}  {d['titulo'][:60]}")


if __name__ == "__main__":
    main()
