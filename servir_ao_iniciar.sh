#!/usr/bin/env bash
# Liga o painel sozinho quando você entra no computador (Mac: launchd; Linux: systemd do usuário).
# Uso: bash servir_ao_iniciar.sh   ·   Para desfazer: bash parar_inicio_automatico.sh
set -e
cd "$(dirname "$0")"
RAIZ="$(pwd)"
PY="$RAIZ/.venv/bin/python"
[ -x "$PY" ] || { echo "Rode primeiro: bash instalar.sh"; exit 1; }
mkdir -p saida

case "$(uname)" in
  Darwin)
    PLIST="$HOME/Library/LaunchAgents/com.radar-vagas.servidor.plist"
    mkdir -p "$HOME/Library/LaunchAgents"
    # plistlib escreve o XML com o escape certo, mesmo com espaço ou acento no caminho
    "$PY" - "$PLIST" "$RAIZ" "$PY" <<'PYEOF'
import plistlib, sys
plist, raiz, py = sys.argv[1:4]
with open(plist, "wb") as f:
    plistlib.dump({"Label": "com.radar-vagas.servidor", "ProgramArguments": [py, "-m", "radar_vagas", "servir"],
                   "WorkingDirectory": raiz, "RunAtLoad": True, "KeepAlive": False,
                   "StandardOutPath": raiz + "/saida/_servidor.log", "StandardErrorPath": raiz + "/saida/_servidor.log"}, f)
PYEOF
    launchctl bootout "gui/$(id -u)/com.radar-vagas.servidor" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    ;;
  Linux)
    UNIT="$HOME/.config/systemd/user/radar-vagas-painel.service"
    mkdir -p "$(dirname "$UNIT")"
    cat > "$UNIT" <<UNITEOF
[Unit]
Description=Painel do Radar de Vagas

[Service]
WorkingDirectory=$RAIZ
ExecStart="$PY" -m radar_vagas servir
Restart=on-failure

[Install]
WantedBy=default.target
UNITEOF
    systemctl --user daemon-reload
    systemctl --user enable --now radar-vagas-painel.service
    ;;
  *) echo "Sistema não suportado por este script."; exit 1 ;;
esac
echo "O painel agora liga sozinho quando você entra no computador (e já foi ligado agora)."
echo "Abra http://localhost:8765 . O link com senha para o celular aparece em saida/_servidor.log no Mac,"
echo "ou rodando 'bash servir.sh' uma vez."
echo "Para desfazer: bash parar_inicio_automatico.sh"
