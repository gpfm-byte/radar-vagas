#!/usr/bin/env bash
# Desfaz o servir_ao_iniciar.sh: para o painel e tira ele da inicialização.
case "$(uname)" in
  Darwin)
    launchctl bootout "gui/$(id -u)/com.radar-vagas.servidor" 2>/dev/null || true
    rm -f "$HOME/Library/LaunchAgents/com.radar-vagas.servidor.plist" ;;
  Linux)
    systemctl --user disable --now radar-vagas-painel.service 2>/dev/null || true
    rm -f "$HOME/.config/systemd/user/radar-vagas-painel.service"
    systemctl --user daemon-reload ;;
esac
echo "Início automático removido e painel parado."
