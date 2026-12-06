#!/usr/bin/env bash
# Teste de falha: ENCERRA uma instância do serviço de trabalho (OCR) com um
# pedido em andamento e anota o horário, para medir o tempo de recuperação.
# Uso: ./scripts/falha.sh [instance-id]
#      sem argumento, encerra a primeira instância InService do grupo de workers.
set -euo pipefail
source "$(dirname "$0")/comum.sh"

GRUPO=$(saida GrupoWorkers)
echo "Instâncias do serviço de trabalho antes da falha:"
instancias_do_grupo "$GRUPO"

ALVO=${1:-$(aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$GRUPO" \
  --query "AutoScalingGroups[0].Instances[?LifecycleState=='InService'] | [0].InstanceId" --output text)}

echo "Pedidos na fila de OCR agora (visíveis / em processamento):"
aws sqs get-queue-attributes --queue-url "$(saida FilaOcr)" \
  --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
  --query 'Attributes' --output table

aws ec2 terminate-instances --instance-ids "$ALVO" --output table \
  --query 'TerminatingInstances[].[InstanceId,PreviousState.Name,CurrentState.Name]'
echo "FALHA: instância $ALVO encerrada às $(date -u '+%Y-%m-%dT%H:%M:%S')Z (UTC) / $(date '+%H:%M:%S') (local)"
echo "Compare com o horário de conclusão mostrado pelo cliente (cliente.py status <id> --acompanhar)."
