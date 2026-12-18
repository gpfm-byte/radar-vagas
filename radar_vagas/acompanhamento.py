"""Acompanhamento das candidaturas: status, data, anotações e histórico de mudanças.

Fica em saida/<candidato>/acompanhamento.json e é a fonte da verdade do progresso.
O painel grava aqui pelo servidor; a planilha é atualizada junto.
Cada registro guarda em `na_planilha` o último valor que o programa escreveu no Excel:
só o que difere disso conta como edição feita pelo usuário na planilha.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from pathlib import Path

STATUS = ["Nova", "Candidatou", "Em processo", "Entrevista", "Proposta", "Recusada", "Sem interesse"]
CHAVE_OK = re.compile(r"^[0-9a-f]{16}$")
_trava = threading.Lock()
VAZIO = {"status": "Nova", "obs": "", "data": ""}


def arquivo(pasta: Path) -> Path:
    return pasta / "acompanhamento.json"


def carregar(pasta: Path) -> dict:
    arq = arquivo(pasta)
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    return {"vagas": {}, "historico": []}


def _salvar(pasta: Path, dados: dict) -> None:
    tmp = arquivo(pasta).with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    for tentativa in range(5):  # no Windows, antivírus ou OneDrive podem segurar o arquivo por instantes
        try:
            os.replace(tmp, arquivo(pasta))
            return
        except PermissionError:
            if tentativa == 4:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.2 * (tentativa + 1))


def agora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _texto(v, limite: int) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError("valor de texto inválido")
    return v[:limite]


def _atualizar(dados: dict, chave: str, status, data_candidatura, obs, info, origem) -> dict:
    reg = dados["vagas"].setdefault(chave, {"status": "Nova"})
    for k in ("titulo", "empresa", "url", "fonte"):
        if info and isinstance(info.get(k), str) and info.get(k):
            reg[k] = info[k][:300]
    if status is not None and status != reg.get("status"):
        dados["historico"].append({"chave": chave, "de": reg.get("status", "Nova"), "para": status,
                                   "quando": agora(), "origem": origem,
                                   "vaga": reg.get("titulo", ""), "empresa": reg.get("empresa", "")})
        reg["status"] = status
        if status == "Candidatou" and not reg.get("data_candidatura") and not data_candidatura:
            reg["data_candidatura"] = dt.date.today().isoformat()
    if data_candidatura is not None:
        reg["data_candidatura"] = data_candidatura
    if obs is not None:
        reg["obs"] = obs
    reg["atualizado"] = agora()
    return reg


def atualizar(pasta: Path, chave: str, *, status=None, data_candidatura=None, obs=None, info=None,
              origem: str = "painel") -> dict:
    """Atualiza uma vaga e registra a mudança de status no histórico. Devolve o registro."""
    if not isinstance(chave, str) or not CHAVE_OK.match(chave):
        raise ValueError("chave inválida")
    status = _texto(status, 40)
    if status is not None and status not in STATUS:
        raise ValueError("status inválido")
    data_candidatura = _texto(data_candidatura, 10)
    if data_candidatura:
        dt.date.fromisoformat(data_candidatura)  # valida AAAA-MM-DD
    obs = _texto(obs, 2000)
    if info is not None and not isinstance(info, dict):
        info = None
    with _trava:
        dados = carregar(pasta)
        reg = _atualizar(dados, chave, status, data_candidatura, obs, info, origem)
        _salvar(pasta, dados)
        return dict(reg)


def valor_planilha(reg: dict) -> dict:
    return {"status": reg.get("status") or "Nova", "obs": reg.get("obs") or "",
            "data": reg.get("data_candidatura") or ""}


def marcar_planilha(pasta: Path, linhas: dict[str, dict]) -> None:
    """Registra o que acabou de ser gravado no Excel, por chave."""
    with _trava:
        dados = carregar(pasta)
        mudou = False
        for chave, reg in dados["vagas"].items():
            if chave in linhas:
                reg["na_planilha"] = valor_planilha(linhas[chave])
                mudou = True
        if mudou:
            _salvar(pasta, dados)


def _data_celula(v) -> str:
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    v = str(v or "").strip()[:10]
    try:
        dt.date.fromisoformat(v)
        return v
    except ValueError:
        return ""


def importar_da_planilha(pasta: Path, linhas_planilha: dict[str, dict]) -> int:
    """Traz para o acompanhamento o que o usuário mudou direto no Excel (diferente do que o programa gravou)."""
    mudou = 0
    with _trava:
        dados = carregar(pasta)
        for chave, ant in linhas_planilha.items():
            if not CHAVE_OK.match(chave):
                continue
            na_planilha = {"status": str(ant.get("status") or "Nova"), "obs": str(ant.get("obs") or ""),
                           "data": _data_celula(ant.get("data_candidatura"))}
            if na_planilha["status"] not in STATUS:
                continue
            reg = dados["vagas"].get(chave, {})
            base = reg.get("na_planilha", VAZIO)
            if na_planilha == base or na_planilha == valor_planilha(reg):
                continue  # o usuário não mexeu nessa linha no Excel, ou já está igual
            _atualizar(dados, chave, na_planilha["status"], na_planilha["data"] or None, na_planilha["obs"],
                       {k: str(ant.get(k) or "") for k in ("titulo", "empresa", "url", "fonte")}, "planilha")
            dados["vagas"][chave]["na_planilha"] = na_planilha
            mudou += 1
        if mudou:
            _salvar(pasta, dados)
    return mudou
