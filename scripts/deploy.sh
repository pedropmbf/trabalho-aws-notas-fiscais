#!/usr/bin/env bash
# Cria ou atualiza TODOS os recursos da solução (R6).
# Uso: ./scripts/deploy.sh
# Requer: AWS CLI configurada com as credenciais da sessão do Learner Lab
# (em ~/.aws/credentials, NUNCA no repositório) e Python 3.
set -euo pipefail
cd "$(dirname "$0")/.."

REGIAO=us-east-1
PILHA=${PILHA:-notas-ocr}
export AWS_DEFAULT_REGION=$REGIAO
export MSYS_NO_PATHCONV=1   # Git Bash (Windows): não converter caminhos "/..." em C:/...
export PATH="$PATH:/c/Program Files/Amazon/AWSCLIV2"
# no Windows, "python3" pode ser só o atalho da Microsoft Store: testamos de verdade
for PY in python3 python py; do "$PY" -c "" 2>/dev/null && break; done

echo ">> [$(date '+%H:%M:%S')] conta e rede"
CONTA=$(aws sts get-caller-identity --query Account --output text)
BUCKET_ARTEFATOS="notas-ocr-artefatos-$CONTA"
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNET_A=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" Name=availability-zone,Values=${REGIAO}a \
  --query 'Subnets[0].SubnetId' --output text)
SUBNET_B=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" Name=availability-zone,Values=${REGIAO}b \
  --query 'Subnets[0].SubnetId' --output text)
IP_EQUIPE="${IP_EQUIPE:-$(curl -s https://checkip.amazonaws.com | tr -d '[:space:]')/32}"
echo "   conta=$CONTA vpc=$VPC subredes=$SUBNET_A,$SUBNET_B ssh liberado para $IP_EQUIPE"

echo ">> [$(date '+%H:%M:%S')] empacotando o código"
aws s3api head-bucket --bucket "$BUCKET_ARTEFATOS" 2>/dev/null || \
  aws s3api create-bucket --bucket "$BUCKET_ARTEFATOS" >/dev/null
VERSAO=$(date +%Y%m%d-%H%M%S)
mkdir -p build
"$PY" - "$VERSAO" <<'EOF'
import shutil, sys
shutil.make_archive(f"build/codigo-{sys.argv[1]}", "zip", "servicos")
EOF
CHAVE="codigo-$VERSAO.zip"
aws s3 cp "build/$CHAVE" "s3://$BUCKET_ARTEFATOS/$CHAVE" --only-show-errors

echo ">> [$(date '+%H:%M:%S')] criando/atualizando a pilha $PILHA (leva alguns minutos)"
aws cloudformation deploy \
  --stack-name "$PILHA" \
  --template-file infra/template.yaml \
  --no-fail-on-empty-changeset \
  --parameter-overrides \
    VpcId="$VPC" SubnetA="$SUBNET_A" SubnetB="$SUBNET_B" IpEquipe="$IP_EQUIPE" \
    ArtifactBucket="$BUCKET_ARTEFATOS" CodeKey="$CHAVE" \
    QtdApi="${QTD_API:-2}" QtdWorkers="${QTD_WORKERS:-2}"

aws cloudformation describe-stacks --stack-name "$PILHA" \
  --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output table
API_URL=$(aws cloudformation describe-stacks --stack-name "$PILHA" \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
echo "$API_URL" > .api_url
echo ">> [$(date '+%H:%M:%S')] pronto. API em $API_URL"
echo "   As instâncias levam ~3 min instalando o Tesseract. Teste: curl $API_URL/saude"
