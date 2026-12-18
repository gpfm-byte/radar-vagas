"""Janela do Radar de Vagas para quem não quer usar o terminal (é o que abre no .exe do Windows)."""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

from . import config, curriculo

FORMATOS = (".pdf", ".docx", ".txt")


class _Saida:
    """Manda os print() do programa para a caixa de mensagens da janela."""

    def __init__(self, fila: queue.Queue):
        self.fila = fila

    def write(self, t: str) -> int:
        if t:
            self.fila.put(t)
        return len(t)

    def flush(self) -> None:
        pass


def abrir_pasta(p: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(p)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)])


def salvar_cargos(texto: str) -> None:
    """Grava os cargos digitados em busca.termos_extras do config.toml."""
    cargos = [c.strip() for c in re.split(r"[,;\n]", texto) if c.strip()]
    lista = "[" + ", ".join('"' + c.replace("\\", "").replace('"', "") + '"' for c in cargos) + "]"
    arq = config.RAIZ / "config.toml"
    s = arq.read_text(encoding="utf-8-sig") if arq.exists() else "[busca]\n"
    if re.search(r"(?m)^termos_extras\s*=.*$", s):
        s = re.sub(r"(?m)^termos_extras\s*=.*$", lambda _: f"termos_extras = {lista}", s, count=1)
    elif "[busca]" in s:
        s = s.replace("[busca]", f"[busca]\ntermos_extras = {lista}", 1)
    else:
        s += f"\n[busca]\ntermos_extras = {lista}\n"
    arq.write_text(s, encoding="utf-8")


def main(fechar_em_ms: int | None = None) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    fila: queue.Queue = queue.Queue()
    sys.stdout = sys.stderr = _Saida(fila)
    estado = {"ocupado": False, "servidor": False}
    cfg = config.carregar()
    porta = int(cfg["servidor"]["porta"])

    raiz = tk.Tk()
    raiz.title("Radar de Vagas")
    raiz.geometry("720x560")
    raiz.minsize(560, 440)
    fr = ttk.Frame(raiz, padding=16)
    fr.pack(fill="both", expand=True)
    fr.columnconfigure(0, weight=1)

    ttk.Label(fr, text="Radar de Vagas", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, sticky="w")
    ttk.Label(fr, text="1. Escolha seu currículo  ·  2. Clique em Buscar vagas  ·  3. O painel abre no navegador",
              foreground="#555").grid(row=1, column=0, sticky="w", pady=(2, 12))

    cv_var = tk.StringVar()
    linha = ttk.Frame(fr)
    linha.grid(row=2, column=0, sticky="ew")
    linha.columnconfigure(1, weight=1)
    ttk.Label(linha, text="Currículo:").grid(row=0, column=0, sticky="w")
    ttk.Label(linha, textvariable=cv_var).grid(row=0, column=1, sticky="w", padx=8)

    def atualizar_cv() -> None:
        cands = curriculo.listar()
        cv_var.set(", ".join(p.name for c in cands for p in c.arquivos) or "nenhum ainda")

    def escolher_cv() -> None:
        arqs = filedialog.askopenfilenames(title="Escolha o currículo (pode marcar as versões em outros idiomas)",
                                           filetypes=[("Currículo", "*.pdf *.docx *.txt")])
        if not arqs:
            return
        antigos = [p for p in config.CURRICULOS.iterdir() if p.is_file() and p.suffix.lower() in FORMATOS]
        if antigos and messagebox.askyesno("Radar de Vagas", "Trocar o currículo atual pelo que você escolheu?\n"
                                           "(Responda Não para manter os dois, por exemplo versões em outros idiomas.)"):
            velho = config.CURRICULOS / "_anteriores"
            velho.mkdir(exist_ok=True)
            for p in antigos:
                shutil.move(str(p), velho / p.name)
        for a in arqs:
            shutil.copy2(a, config.CURRICULOS / Path(a).name)
        atualizar_cv()

    ttk.Button(linha, text="Escolher currículo...", command=escolher_cv).grid(row=0, column=2)

    ttk.Label(fr, text="Cargos que você quer (opcional, separe por vírgula):").grid(row=3, column=0, sticky="w", pady=(12, 2))
    cargos = ttk.Entry(fr)
    cargos.grid(row=4, column=0, sticky="ew")
    cargos.insert(0, ", ".join(cfg["busca"]["termos_extras"]))

    botoes = ttk.Frame(fr)
    botoes.grid(row=5, column=0, sticky="w", pady=12)
    log = tk.Text(fr, height=14, wrap="word", state="disabled", font=("Consolas", 10))
    log.grid(row=6, column=0, sticky="nsew")
    fr.rowconfigure(6, weight=1)

    def escrever() -> None:
        try:
            while True:
                t = fila.get_nowait()
                log.configure(state="normal")
                log.insert("end", t)
                log.see("end")
                log.configure(state="disabled")
        except queue.Empty:
            pass
        raiz.after(150, escrever)

    def ligar_painel(abrir: bool = True) -> None:
        if not estado["servidor"]:
            from .servidor import servir
            estado["servidor"] = True
            threading.Thread(target=servir, args=(porta, bool(cfg["servidor"]["rede_local"])), daemon=True).start()
        if abrir:
            raiz.after(800, lambda: webbrowser.open(f"http://localhost:{porta}/"))

    def buscar() -> None:
        if estado["ocupado"]:
            return
        if not curriculo.listar():
            messagebox.showinfo("Radar de Vagas", "Escolha seu currículo primeiro.")
            return
        salvar_cargos(cargos.get())
        estado["ocupado"] = True
        b_buscar.configure(state="disabled", text="Buscando...")

        def trabalho() -> None:
            from .__main__ import analisar
            try:
                c = config.carregar()
                for cand in curriculo.listar():
                    analisar(c, cand)
                print("\nPronto. Abrindo o painel no navegador...\n")
                raiz.after(0, ligar_painel)
            except Exception:
                print("\nAlgo deu errado:\n" + traceback.format_exc())
            finally:
                estado["ocupado"] = False
                raiz.after(0, lambda: b_buscar.configure(state="normal", text="Buscar vagas"))

        threading.Thread(target=trabalho, daemon=True).start()

    b_buscar = ttk.Button(botoes, text="Buscar vagas", command=buscar)
    b_buscar.pack(side="left")
    ttk.Button(botoes, text="Abrir painel", command=ligar_painel).pack(side="left", padx=8)
    ttk.Button(botoes, text="Abrir pasta dos arquivos", command=lambda: abrir_pasta(config.RAIZ)).pack(side="left")

    print(f"Seus arquivos ficam em: {config.RAIZ}\n"
          "A busca leva de 3 a 10 minutos. Deixe esta janela aberta enquanto usa o painel.\n")
    atualizar_cv()
    escrever()
    if fechar_em_ms:  # usado no teste automático do .exe
        raiz.after(fechar_em_ms, raiz.destroy)
    raiz.mainloop()


def verificar() -> int:
    """Teste rápido usado na montagem do .exe: carrega tudo o que o programa precisa, sem abrir janela."""
    import docx  # noqa: F401
    import httpx  # noqa: F401
    import openpyxl  # noqa: F401
    import pypdf  # noqa: F401

    from . import avaliacao, salario, servidor  # noqa: F401
    from .modelos import Vaga
    from .perfil import norm
    assert salario.faixas(), "salarios.toml não foi encontrado"
    v = Vaga(fonte="t", titulo="Analista de dados júnior", empresa="X", url="https://x.y/1", local="Brasil",
             descricao="Vaga remota para analista de dados com Excel e Power BI. " * 10)
    pf = {"cargos_alvo": ["analista de dados"], "areas": ["Dados"], "ferramentas": ["Excel"], "idiomas": [],
          "anos_experiencia": 1, "nivel": "júnior"}
    s = avaliacao.sinais(v, pf, "Brasil")
    print("nota", avaliacao.nota(s), "pedida", salario.pedida(v, s)[0], "pasta", config.RAIZ, norm("ok"))
    return 0


def iniciar(argv: list[str]) -> int:
    if "--verificar" in argv:
        return verificar()
    main(3000 if "--teste-janela" in argv else None)
    return 0


if __name__ == "__main__":
    sys.exit(iniciar(sys.argv))
