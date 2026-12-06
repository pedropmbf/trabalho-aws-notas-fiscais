#!/usr/bin/env bash
# Muda a quantidade de instâncias de um serviço.
# Uso: ./scripts/escalar.sh workers 1   (medir o tempo com uma instância, R2)
#      ./scripts/escalar.sh workers 2   (volta ao normal)
#      ./scripts/escalar.sh api 0 && ./scripts/escalar.sh workers 0   (pausar e economizar crédito)
set -euo pipefail
source "$(dirname "$0")/comum.sh"

case "${1:-}" in
  workers) GRUPO=$(saida GrupoWorkers) ;;
  api)     GRUPO=$(saida GrupoApi) ;;
  *) echo "uso: $0 workers|api QUANTIDADE"; exit 1 ;;
esac
QTD=${2:?informe a quantidade}

aws autoscaling update-auto-scaling-group --auto-scaling-group-name "$GRUPO" --desired-capacity "$QTD"
echo "$1 -> $QTD instância(s). Situação atual:"
instancias_do_grupo "$GRUPO"
