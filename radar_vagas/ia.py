"""Chamadas ao Claude: extrair o perfil do currículo e avaliar vagas em lotes."""
from __future__ import annotations

import json

import anthropic
import pydantic

from .curriculo import Candidato, bloco_para_claude, idioma_provavel
from .modelos import LoteAvaliacoes, Perfil, Vaga

LIMITE_DESCRICAO = 12000  # caracteres por vaga; descrições maiores são cortadas e o corte é registrado
BETAS = ["server-side-fallback-2026-07-01"]


class ErroIA(RuntimeError):
    pass


class ErroCredencial(ErroIA):
    pass


class ErroConexao(ErroIA):
    pass


def cliente() -> anthropic.Anthropic:
    # Usa ANTHROPIC_API_KEY ou o login feito com `ant auth login`.
    return anthropic.Anthropic()


def _chamar(cli: anthropic.Anthropic, cfg: dict, formato, system, conteudo):
    try:
        resp = cli.beta.messages.parse(
            model=cfg["ia"]["modelo"],
            max_tokens=16000,
            betas=BETAS,
            fallbacks="default",  # se o modelo recusar por política, o servidor tenta o modelo reserva
            output_config={"effort": cfg["ia"]["esforco"]},
            system=system,
            messages=[{"role": "user", "content": conteudo}],
            output_format=formato,
        )
    except anthropic.AuthenticationError as e:
        raise ErroCredencial("Credencial do Claude inválida. Rode `ant auth login` ou defina ANTHROPIC_API_KEY.") from e
    except anthropic.PermissionDeniedError as e:
        raise ErroIA(f"Sem permissão na API do Claude: {e.message}") from e
    except anthropic.RateLimitError as e:
        raise ErroIA("Limite de uso da API atingido mesmo após novas tentativas. Tente mais tarde.") from e
    except anthropic.BadRequestError as e:
        raise ErroIA(f"Pedido recusado pela API: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise ErroIA(f"Erro da API ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:  # inclui o tempo esgotado (APITimeoutError)
        raise ErroConexao("Sem conexão com a API do Claude, ou ela demorou demais. Verifique a internet.") from e
    except pydantic.ValidationError as e:  # o SDK valida antes de devolver: resposta cortada ou fora do formato
        raise ErroIA("Resposta cortada ou fora do formato esperado.") from e
    if resp.stop_reason == "refusal":
        raise ErroIA("O modelo recusou o pedido.")
    if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
        raise ErroIA("Resposta incompleta do modelo.")
    return resp.parsed_output


SISTEMA_PERFIL = (
    "Você analisa currículos para um radar pessoal de vagas. Extraia um perfil fiel ao currículo: "
    "não invente experiência, ferramentas ou idiomas que não estejam nele. Para cargos_alvo e termos_busca, "
    "proponha cargos e termos que o candidato tem chance real de conseguir, no nível de senioridade dele, "
    "nos idiomas em que os anúncios costumam aparecer (inglês e português, e espanhol se ele falar espanhol)."
)


def extrair_perfil(cli: anthropic.Anthropic, cfg: dict, cand: Candidato) -> Perfil:
    versoes = ", ".join(f"{p.name} ({idioma_provavel(p)})" for p in cand.arquivos)
    conteudo = [bloco_para_claude(cand.principal),
                {"type": "text", "text": f"Versões disponíveis do currículo: {versoes}. "
                                         f"País de busca: {cfg['busca']['pais']}. Extraia o perfil."}]
    return _chamar(cli, cfg, Perfil, SISTEMA_PERFIL, conteudo)


def _sistema_avaliacao(perfil: Perfil, cfg: dict, versoes: list[str]) -> list[dict]:
    texto = f"""Você avalia vagas de emprego para um candidato. Responda em português do Brasil.

Perfil do candidato (extraído do currículo):
{perfil.model_dump_json(indent=1)}

Versões do currículo disponíveis: {", ".join(versoes)}.
País onde o candidato mora: {cfg['busca']['pais']}.

Para cada vaga, devolva uma avaliação com a mesma `chave` recebida.
- nota (0 a 100): compatibilidade real. Pese área e função, anos de experiência pedidos contra os do candidato,
  ferramentas exigidas que ele não tem, idiomas, se aceita quem mora em {cfg['busca']['pais']}, e senioridade.
  90+ = encaixe quase perfeito; 70-89 = boa aposta; 50-69 = possível com lacunas; abaixo de 50 = pouco provável.
  Se a vaga vier só com título, sem descrição, limite a nota a 70 e diga em `porque` que faltou descrição.
- porque: uma frase objetiva, citando o que bate e o que falta.
- aceita_candidato: "sim", "não" ou "incerto" para quem mora em {cfg['busca']['pais']}.
- salario_informado: copie a faixa do anúncio ou do campo salário; vazio se não houver.
- pedida_salarial: só se o anúncio NÃO informar salário. Valor único, ambicioso mas defensável para o nível do
  candidato, com moeda, período e regime (ex.: "R$ 4.500/mês (CLT)" ou "US$ 1.800/mês (contrato)").
  Vagas no Brasil em reais; vagas estrangeiras remotas em dólar. Estágio: bolsa mensal.
- base_pedida: a faixa de mercado que você estima para o cargo, dizendo que é estimativa sua.
- curriculo_recomendado: qual versão enviar, conforme o idioma do anúncio.
Não invente requisitos que não estejam no anúncio."""
    return [{"type": "text", "text": texto, "cache_control": {"type": "ephemeral"}}]


def avaliar(cli: anthropic.Anthropic, cfg: dict, perfil: Perfil, versoes: list[str], vagas: list[Vaga],
            log=print, ao_terminar_lote=None) -> dict[str, dict]:
    """Avalia em lotes. Devolve {chave: avaliação}.

    Lote que falha fica com a pré-nota; sem conexão, para e devolve o que já avaliou; credencial inválida
    no primeiro lote interrompe. `ao_terminar_lote(novas)` recebe cada lote assim que ele volta."""
    sistema = _sistema_avaliacao(perfil, cfg, versoes)
    tam = max(1, int(cfg["ia"]["vagas_por_lote"]))
    resultado: dict[str, dict] = {}
    cortadas = 0
    for i in range(0, len(vagas), tam):
        lote = vagas[i:i + tam]
        itens = []
        for v in lote:
            desc = v.descricao
            if len(desc) > LIMITE_DESCRICAO:
                desc, cortadas = desc[:LIMITE_DESCRICAO] + " [...]", cortadas + 1
            itens.append({"chave": v.chave, "titulo": v.titulo, "empresa": v.empresa, "local": v.local,
                          "tipo": v.tipo, "salario_no_anuncio": v.salario, "fonte": v.fonte,
                          "descricao": desc or "(sem descrição: avalie pelo título)"})
        conteudo = [{"type": "text", "text": "Avalie estas vagas:\n" + json.dumps(itens, ensure_ascii=False)}]
        try:
            lote_av = _chamar(cli, cfg, LoteAvaliacoes, sistema, conteudo)
        except ErroCredencial:
            if not resultado:
                raise
            log("  IA: a credencial parou de valer no meio; guardei o que já foi avaliado")
            break
        except ErroConexao as e:
            log(f"  IA: {e} Parei no lote {i // tam + 1}; guardei o que já foi avaliado")
            break
        except ErroIA as e:
            log(f"  IA: lote {i // tam + 1} falhou ({e}); essas vagas ficam com a pré-nota")
            continue
        chaves_lote = {v.chave for v in lote}
        novas = {}
        for a in lote_av.avaliacoes:
            if a.chave not in chaves_lote:
                continue  # o modelo trocou ou inventou a chave
            d = a.model_dump()
            d["nota"] = max(0, min(100, int(d["nota"])))
            novas[a.chave] = d
        resultado.update(novas)
        if ao_terminar_lote and novas:
            ao_terminar_lote(novas)
        log(f"  IA: {min(i + tam, len(vagas))}/{len(vagas)} vagas avaliadas")
    if cortadas:
        log(f"  IA: {cortadas} descrições passavam de {LIMITE_DESCRICAO} caracteres e foram cortadas")
    return resultado
