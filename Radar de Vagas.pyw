"""Abre a janela do Radar de Vagas (é este arquivo que vira o .exe)."""
import sys

from radar_vagas.app import iniciar

if __name__ == "__main__":
    sys.exit(iniciar(sys.argv))
