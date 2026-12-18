#!/usr/bin/env bash
cd "$(dirname "$0")" && .venv/bin/python -m radar_vagas analisar "$@"
