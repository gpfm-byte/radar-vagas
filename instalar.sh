#!/usr/bin/env bash
# Instala o Radar de Vagas no Mac ou no Linux: cria o ambiente Python e instala as dependências.
# Uso: bash instalar.sh
set -e
cd "$(dirname "$0")"

PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Não encontrei o Python 3.11 ou mais novo."
  echo "  Mac: baixe o instalador em https://www.python.org/downloads/ (ou rode: brew install python@3.12)"
  echo "  Linux: instale o pacote python3 da sua distribuição (3.11 ou mais novo)"
  exit 1
fi

echo "Usando $($PY --version). Criando o ambiente..."
"$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
[ -f links.txt ] || cp links.exemplo.txt links.txt
chmod +x analisar.sh servir.sh servir_ao_iniciar.sh parar_inicio_automatico.sh 2>/dev/null || true
echo
echo "Pronto. Coloque seu currículo na pasta curriculos e rode: bash analisar.sh"
