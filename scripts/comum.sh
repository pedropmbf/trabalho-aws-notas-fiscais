#!/usr/bin/env bash
# Funções usadas pelos outros scripts.
export AWS_DEFAULT_REGION=us-east-1
export MSYS_NO_PATHCONV=1   # Git Bash (Windows): não converter caminhos "/..." em C:/...
export PATH="$PATH:/c/Program Files/Amazon/AWSCLIV2"
PILHA=${PILHA:-notas-ocr}

saida() {  # saida NomeDoOutput -> valor do output da pilha
  aws cloudformation describe-stacks --stack-name "$PILHA" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

instancias_do_grupo() {  # instancias_do_grupo NomeDoGrupo -> id, zona e estado
  aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$1" \
    --query 'AutoScalingGroups[0].Instances[].[InstanceId,AvailabilityZone,LifecycleState,HealthStatus]' \
    --output table
}
