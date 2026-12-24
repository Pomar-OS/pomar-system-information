#!/usr/bin/env bash
# Informações do Sistema (estilo macOS). Idempotente.
#   /usr/local/bin/macbook-infosistema
#   /usr/local/share/applications/macbook-infosistema.desktop
# Sem pacote novo (python3-pyqt5 já instalado). Uso (root): instalar.sh [--remover]
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" = 0 ] || { echo "ERRO: execute como root" >&2; exit 1; }
APPS=/usr/local/share/applications
if [ "${1:-}" = --remover ]; then
  rm -f /usr/local/bin/macbook-infosistema "$APPS/macbook-infosistema.desktop"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "infosistema: removido"; exit 0
fi
install -Dm755 "$AQUI/infosistema.py" /usr/local/bin/macbook-infosistema
install -Dm644 "$AQUI/macbook-infosistema.desktop" "$APPS/macbook-infosistema.desktop"
python3 -m py_compile /usr/local/bin/macbook-infosistema
rm -rf /usr/local/bin/__pycache__
update-desktop-database "$APPS" 2>/dev/null || true
echo "infosistema: instalado"
