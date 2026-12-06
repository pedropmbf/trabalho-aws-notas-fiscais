#!/usr/bin/env bash
# Remove TODOS os recursos criados (rodar depois da apresentação ou ao fim de cada sessão).
set -euo pipefail
source "$(dirname "$0")/comum.sh"

CONTA=$(aws sts get-caller-identity --query Account --output text)
if aws cloudformation describe-stacks --stack-name "$PILHA" >/dev/null 2>&1; then
  for b in $(saida BucketImagens) $(saida BucketTextos); do
    echo "esvaziando s3://$b"
    aws s3 rm "s3://$b" --recursive --only-show-errors || true
  done
  echo "removendo a pilha $PILHA..."
  aws cloudformation delete-stack --stack-name "$PILHA"
  aws cloudformation wait stack-delete-complete --stack-name "$PILHA"
fi
aws s3 rb "s3://notas-ocr-artefatos-$CONTA" --force 2>/dev/null || true
rm -f .api_url
echo "tudo removido."
