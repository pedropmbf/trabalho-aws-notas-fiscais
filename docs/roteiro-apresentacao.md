# Roteiro da apresentação (10 min) e checklist

## Antes do encontro (≥ 30 min antes)

1. Iniciar o Learner Lab, copiar as credenciais para `~/.aws/credentials`.
2. `./scripts/deploy.sh` (**rodar ao vivo vale 0,2**; se não der tempo, mostrar a saída/horário da última execução e a pilha no console do CloudFormation).
3. `./scripts/situacao.sh`: 2 APIs e 2 workers `InService`/`Healthy`, `curl .../saude` respondendo.
4. Gerar os dados: `python gerador/gerar_notas.py --quantidade 300 --saida dados`.
5. Abrir abas no console: CloudFormation (pilha), EC2 (instâncias com zona), SQS, DynamoDB (tabelas), S3, Pricing Calculator (link salvo).
6. Abrir dois terminais Git Bash na pasta do projeto.

## Durante (ordem obrigatória)

| Parte | Tempo | Quem | O que fazer |
|---|---|---|---|
| Implantação | 1 min | Integrante 1 | Mostrar `deploy.sh` rodando ou a pilha `notas-ocr` com o horário da última atualização |
| Arquitetura | 2 min | Integrante 1 | Diagrama; padrão entrada + fila + trabalhadores e por quê (OCR demorado e independente; falha não perde trabalho) |
| Comunicação | 2 min | Integrante 2 | `python cliente/cliente.py enviar dados/notas.zip --chave demo-1 --acompanhar` (mostra a instância que atendeu e os workers trabalhando). Repetir o MESMO comando: HTTP 200, mesmo `pedido_id`, `"repetido": true`, fila não aumenta. Mostrar timeout/retry no código |
| Dados | 1,5 min | Integrante 3 | Console do DynamoDB (tabelas; replicação automática em 3 zonas), S3. Tabela de consistência: status e lançamento com `ConsistentRead=True`; relatório mensal (`cliente.py relatorio 2026-11`) pode atrasar até ~31 s. Mostrar notas DUPLICADA (segunda foto da mesma nota) |
| Falha | 2,5 min | Integrante 4 | Terminal 1: `cliente.py enviar dados/notas.zip --chave falha-1 --acompanhar`. Após ~10 s, terminal 2: `./scripts/falha.sh`. Mostrar a contagem de uma instância parando, `reprocessadas` > 0 e `CONCLUIDO` com `processadas == total`. Informar o tempo falha → conclusão |
| Custo | 1 min | Integrante 2/3 | Estimativa na calculadora, total, item mais caro, proposta de redução |

Use uma `--chave` nova para cada envio "de verdade" (`demo-1`, `falha-1`...), senão a API devolve o pedido antigo.
No teste de falha, o pedido precisa durar ≥ 30 s: 300 imagens com 2 × t3.small levam bem mais que isso.

## Depois

`./scripts/destruir.sh` (o enunciado exige remover os recursos).

## Perguntas prováveis da arguição (cada um deve saber responder todas)

- Por que fila e não chamada REST direta para os workers?
- O que acontece com a mensagem quando a instância é encerrada? O que é o *visibility timeout* e o batimento?
- Se o worker publicar o resultado e morrer antes de apagar a mensagem, a nota é lançada duas vezes? Por quê não?
- Como funciona a chave de idempotência no POST? E se a API cair entre gravar o pedido e enfileirar?
- Qual leitura precisa da versão mais recente e como o código garante isso (`ConsistentRead`)? Por que o relatório pode atrasar?
- Onde estão as cópias dos dados (S3, SQS, DynamoDB em várias zonas)?
- Onde está o paralelismo? (processos por instância × instâncias; uma imagem por processo; `OMP_THREAD_LIMIT=1`)
- Como os serviços acessam a AWS sem chave no código? (`LabInstanceProfile`/`LabRole`)
- O que os grupos de segurança liberam? (ALB: 80; API: 8000 só do ALB e 22 só do IP da equipe; workers: só 22 da equipe)
- O que é a DLQ e quando uma mensagem vai para lá?
- Qual o item mais caro e como reduzir?
