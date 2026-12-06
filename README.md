# Tema B: Leitura de notas fiscais na nuvem

Sistema distribuído na AWS que recebe fotos de notas fiscais e devolve **fornecedor, data e valor** de
cada uma, com OCR feito pelo Tesseract **em paralelo** (uma imagem por processo, em duas instâncias e duas zonas).

```
cliente ──HTTP──▶ ALB ──▶ entrada (API, 2 instâncias, us-east-1a/b) ──SQS "ocr"──▶ ocr-worker (2 instâncias, us-east-1a/b)
                                │  ▲                                                     │
                                │  └──────────────── SQS "resultados" ◀──────────────────┘
                                ▼
                 S3 imagens · DynamoDB pedidos/itens/lancamentos            S3 textos (texto bruto do OCR)
```

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `servicos/entrada/` | API REST (FastAPI): recebe o .zip, enfileira, registra resultados, consultas |
| `servicos/ocr-worker/` | Serviço de trabalho: consome a fila, roda o Tesseract, extrai os campos |
| `infra/template.yaml` | CloudFormation com **todos** os recursos (S3, SQS, DynamoDB, ALB, ASGs, SGs) |
| `scripts/` | `deploy.sh`, `destruir.sh`, `falha.sh`, `escalar.sh`, `situacao.sh` |
| `gerador/` | Gera as 300 notas fiscais fictícias e o gabarito |
| `cliente/` | Cliente de teste: envia pedido, acompanha, relatório, confere o acerto |
| `docs/` | Material para o documento de arquitetura e roteiro da apresentação |

## Pré-requisitos

- AWS CLI v2 e Python 3.10+ na máquina de quem vai implantar (no Windows, rode os scripts no **Git Bash**).
- Credenciais da sessão do **AWS Academy Learner Lab**: em *AWS Details → AWS CLI*, copie o bloco para
  `~/.aws/credentials`. **Nunca** coloque essas chaves no repositório (elas mudam a cada sessão).
- `pip install -r cliente/requirements.txt`

## Implantar

```bash
./scripts/deploy.sh          # cria ou atualiza tudo (~5 min); grava o endereço da API em .api_url
./scripts/situacao.sh        # instâncias, filas e saúde da API
```

As instâncias levam cerca de 3 minutos depois de criadas para instalar o Tesseract e subir o serviço.
Rodar o `deploy.sh` de novo publica uma nova versão do código e troca as instâncias uma a uma.

## Enviar um pedido de teste

```bash
python gerador/gerar_notas.py --quantidade 300 --saida dados     # gera dados/notas.zip e dados/gabarito.csv
python cliente/cliente.py enviar dados/notas.zip --acompanhar      # envia e acompanha até concluir
python cliente/cliente.py enviar dados/notas.zip                   # repetição: mesmo pedido_id, "repetido": true
python cliente/cliente.py relatorio 2026-11                        # relatório mensal de gastos
python cliente/cliente.py conferir <pedido_id> dados/gabarito.csv  # taxa de acerto do OCR
```

Com `curl`:

```bash
curl -F arquivo=@dados/notas.zip -H "Idempotency-Key: teste-1" $(cat .api_url)/pedidos
curl $(cat .api_url)/pedidos/<pedido_id>
```

## Teste de falha

Terminal 1: `python cliente/cliente.py enviar dados/notas.zip --chave falha-1 --acompanhar`

Terminal 2, com o pedido em andamento: `./scripts/falha.sh` (encerra uma instância de OCR e mostra o horário).

O cliente mostra a contagem da instância encerrada parando, as imagens que ela segurava voltando à fila
(campo `reprocessadas`) e o pedido concluído pela outra instância, sem duplicação (`processadas == total`).
Tempo de recuperação = horário de conclusão − horário da falha.

## Medir 1 instância × 2 instâncias (R2)

```bash
./scripts/escalar.sh workers 1   # espere a instância sair
python cliente/cliente.py enviar dados/notas.zip --chave bench-1x --acompanhar
./scripts/escalar.sh workers 2   # espere ~3 min a nova ficar pronta
python cliente/cliente.py enviar dados/notas.zip --chave bench-2x --acompanhar
```

Use uma chave diferente em cada medição: com a mesma chave a API devolve o pedido já feito.

## Economizar crédito e remover

```bash
./scripts/escalar.sh workers 0 && ./scripts/escalar.sh api 0   # pausa as instâncias (o ALB continua cobrando)
./scripts/destruir.sh                                            # remove TUDO (faça ao fim de cada sessão)
```
