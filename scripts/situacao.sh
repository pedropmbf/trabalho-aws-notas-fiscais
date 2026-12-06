#!/usr/bin/env bash
# Mostra as instâncias de cada serviço, as filas e a saúde no balanceador.
set -euo pipefail
source "$(dirname "$0")/comum.sh"

echo "== serviço de entrada (API)"; instancias_do_grupo "$(saida GrupoApi)"
echo "== serviço de trabalho (OCR)"; instancias_do_grupo "$(saida GrupoWorkers)"
for f in FilaOcr FilaResultados FilaOcrDlq; do
  echo "== $f"
  aws sqs get-queue-attributes --queue-url "$(saida $f)" \
    --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
    --query 'Attributes' --output table
done
echo "== API: $(cat .api_url 2>/dev/null || saida ApiUrl)"
curl -s --max-time 5 "$(saida ApiUrl)/saude" || echo "(API ainda não responde)"
echo
