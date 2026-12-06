# Material de apoio para o documento de arquitetura (PDF, até 8 páginas)

> **Atenção (seção 8 do enunciado):** "as decisões de arquitetura e o texto do documento são da equipe".
> Este arquivo reúne os **fatos técnicos** da implementação (valores de prazo, tabelas, onde cada dado fica)
> para a equipe conferir e **escrever o documento com as próprias palavras**. Não copiem este texto no PDF.
> Os números marcados com **[medir]** só existem depois do teste na AWS.

---

## 1. Tema

- **O que faz:** recebe um .zip com fotos de notas fiscais e devolve, para cada uma, fornecedor, CNPJ,
  número, data e valor; lança cada nota uma única vez e gera o relatório mensal de gastos.
- **Quem usa:** setor financeiro/contábil de uma empresa (ou um escritório de contabilidade) que recebe
  fotos de notas dos funcionários para reembolso e lançamento.
- **Requisito principal:** carga de 300 imagens por pedido; o usuário recebe o número de acompanhamento
  na hora (sem esperar o OCR); o processamento continua se uma instância cair.

## 2. Arquitetura

Padrão: **serviço de entrada + fila + trabalhadores**.

Requisito que justifica: o OCR é demorado (≈1–2 s por imagem, minutos para 300) e cada imagem é
independente. Com fila, a resposta ao usuário é imediata, os trabalhadores puxam o trabalho no ritmo
que conseguem, e a mensagem só sai da fila depois do resultado publicado: se a instância morrer, a
imagem volta para a fila (R5) sem o usuário reenviar nada.

Diagrama: ver `docs/diagrama.mmd` (Mermaid; cole em https://mermaid.live para exportar PNG/SVG).

## 3. Serviços

| Serviço | O que faz | Dados que possui | Como é chamado | Cópias / zonas |
|---|---|---|---|---|
| **entrada** (API) | Recebe o .zip, guarda imagens, enfileira 1 mensagem por imagem, devolve `pedido_id`; consome resultados e lança cada nota uma vez; consultas de situação e relatório | Bucket S3 `imagens`; DynamoDB `pedidos`, `itens`, `lancamentos` | REST/HTTP via ALB (`POST /pedidos`, `GET /pedidos/{id}`, `GET /relatorios/{mes}`, `GET /saude`); lê a fila `resultados` | 2 instâncias t3.micro, us-east-1a e us-east-1b (ASG + ALB com health check em `/saude`) |
| **ocr-worker** | Retira mensagens da fila `ocr`, baixa a imagem, roda o Tesseract (1 imagem por processo, N processos = nº de vCPUs), extrai os campos, publica o resultado | Bucket S3 `textos` (texto bruto lido pelo OCR) | Mensagens SQS na fila `ocr` (não tem porta aberta) | 2 instâncias t3.small, us-east-1a e us-east-1b (ASG) |

Por que o worker não grava direto nas tabelas: cada serviço é dono dos próprios dados (R1). O worker
devolve o resultado por mensagem e quem decide se a nota é nova ou repetida é o serviço de entrada.

## 4. Comunicação

| Chamada | Prazo de espera | Tentativas | Espera entre tentativas | Efeito duplicado evitado por |
|---|---|---|---|---|
| Cliente → API `POST /pedidos` | conexão 3 s, leitura 120 s | até 4 novas (urllib3 `Retry`, também no POST) | 1, 2, 4, 8 s (`backoff_factor=1`) | Cabeçalho `Idempotency-Key` (padrão: SHA-256 do .zip). `pedido_id` = hash da chave; `put_item` condicional `attribute_not_exists` → a repetição devolve o mesmo pedido (HTTP 200, `"repetido": true`) e não enfileira de novo |
| Cliente → API `GET` | 3 s / 60 s | até 4 | 1, 2, 4, 8 s | Leitura: repetir não muda nada |
| API → S3 `put_object` (imagens) | conexão 2 s, leitura 10 s | até 4 (botocore modo `standard`) | exponencial com jitter (base 1 s, teto 20 s) | Mesma chave `pedidos/{id}/{arquivo}`: repetir sobrescreve com o mesmo conteúdo |
| API → SQS `send_message_batch` | 2 s / 10 s | 4 (botocore) + até 5 reenvios só das entradas recusadas | 0,2·2ⁿ s | Mensagem repetida gera resultado repetido, descartado no registro (ver abaixo) |
| Worker → SQS `receive_message` | 2 s / 30 s (long polling de 20 s) | 4 | exponencial | — |
| Worker → SQS `change_message_visibility` (batimento a cada 10 s) | 2 s / 10 s | 4 | exponencial | Operação idempotente (define o prazo, não soma) |
| Worker → S3 `get_object` / `put_object` (texto) | 2 s / 10 s | 4 | exponencial | Mesma chave `{pedido}/{imagem}.txt` |
| Worker → Tesseract (local) | 60 s por imagem (`timeout` do pytesseract) | mensagem volta à fila; na 4ª tentativa publica resultado de FALHA; DLQ após 5 recebimentos | prazo de visibilidade (30 s) | — |
| Worker → SQS `send_message` (resultado) | 2 s / 10 s | 4 | exponencial | Resultado repetido descartado na API |
| API → DynamoDB (todas) | 2 s / 10 s | 4 | exponencial | Escritas condicionais (abaixo) |

**Registro do resultado (`registrar_resultado`, em `servicos/entrada/app.py`):**
1. `lancamentos.put_item` com `attribute_not_exists(chave)`, chave = CNPJ + número da nota. Se já existe e
   é de outra imagem → **DUPLICADA**; se é da mesma imagem → é a nossa repetição, continua LANCADA.
2. `TransactWriteItems`: grava o item `(pedido_id, imagem_id)` **só se não existe** e soma 1 no contador
   do pedido. Ou acontecem as duas ou nenhuma → resultado repetido não conta em dobro.
3. Marca o pedido CONCLUIDO quando `processadas >= total` (condicional, só uma vez).

## 5. Dados e consistência

| Dado | Onde fica | Quem escreve | Quem lê | Cópia | Pode vir desatualizado? |
|---|---|---|---|---|---|
| Imagens das notas | S3 `imagens` | entrada | ocr-worker | S3 guarda em ≥3 zonas | Não: S3 tem consistência forte de leitura após escrita |
| Texto bruto do OCR | S3 `textos` | ocr-worker | equipe (auditoria) | S3, ≥3 zonas | Não (consistência forte do S3) |
| Pedido de imagem (mensagem) | SQS `ocr` (+ DLQ) | entrada | ocr-worker | SQS replica em várias zonas | Entrega "pelo menos uma vez": pode chegar repetida → tratada pela idempotência |
| Resultado do OCR (mensagem) | SQS `resultados` (+ DLQ) | ocr-worker | entrada | SQS, várias zonas | Idem |
| Situação do pedido (status, contadores) | DynamoDB `pedidos` | entrada | entrada (`GET /pedidos/{id}`) | DynamoDB replica em 3 zonas | **Não.** Leitura forte (`ConsistentRead=True`, vai à réplica líder) |
| Resultado de cada imagem | DynamoDB `itens` | entrada | entrada | 3 zonas | **Não.** `Query` com `ConsistentRead=True` |
| **Registro de lançamento da nota** (exemplo do enunciado) | DynamoDB `lancamentos` | entrada | entrada | 3 zonas | **Não.** Escrita condicional + `GetItem` com leitura forte: cada nota é lançada uma única vez |
| **Relatório mensal de gastos** (exemplo do enunciado) | Índice GSI `por_mes` de `lancamentos` + cache em memória da API | (derivado) | entrada (`GET /relatorios/{mes}`) | 3 zonas | **Sim, até ~31 s**: GSI é eventualmente consistente (normalmente < 1 s) + cache de 30 s. A resposta informa `pode_estar_desatualizado_ate_s` |

Observação para a arguição: DynamoDB não tem "primário" exposto como RDS; o equivalente a "ir ao primário"
é `ConsistentRead=True` (lê da réplica líder da partição). GSIs **não** aceitam leitura forte, por isso o
relatório pode atrasar.

## 6. Falhas

| O que falha | O que o usuário percebe | O que a arquitetura faz | Tempo de recuperação |
|---|---|---|---|
| Instância de OCR encerrada com imagens em processamento | O pedido continua; o progresso desacelera | O batimento para; as mensagens voltam à fila após ≤30 s e a outra instância processa. O ASG cria uma instância substituta (~3–4 min) | **[medir]** falha → conclusão |
| Instância de OCR morre após publicar o resultado e antes de apagar a mensagem | Nada | A imagem é processada de novo; o resultado repetido é descartado (transação condicional) | — |
| Instância da API encerrada | Requisições em andamento nela falham; o cliente repete (retry) e o ALB manda para a outra | ALB tira a instância após 2 health checks falhos (~20 s); ASG substitui | **[medir]** |
| API cai no meio do `POST` (pedido gravado como RECEBENDO) | Cliente recebe erro e repete com a mesma chave | A API vê RECEBENDO e publica de novo (idempotente) | imediato após a repetição |
| Uma zona inteira (us-east-1a) fora | Metade da capacidade | A outra zona continua (API e OCR); ASG recria na zona disponível | — |
| Imagem ilegível / Tesseract trava | Item fica como FALHA ou REVISAR | Prazo de 60 s no OCR; 4 tentativas; depois resultado de FALHA; DLQ como última rede | — |
| DynamoDB/SQS/S3 lentos (throttling) | Mais lento | Novas tentativas com backoff exponencial | — |

## 7. Custo (preencher na AWS Pricing Calculator: https://calculator.aws, região us-east-1, 730 h/mês)

Valores de referência **aproximados** (preço sob demanda, conferir na calculadora e salvar o link):

| Recurso | Quantidade | ≈ US$/mês |
|---|---|---|
| EC2 t3.small (OCR) | 2 × 730 h | 30,37 |
| EC2 t3.micro (API) | 2 × 730 h | 15,18 |
| Application Load Balancer | 730 h + ~1 LCU | 22,27 |
| IPv4 público (4 instâncias + 2 do ALB) | 6 × 730 h × 0,005 | 21,90 |
| EBS gp3 8 GB | 4 volumes | 2,56 |
| DynamoDB sob demanda | poucos milhares de escritas/mês | < 1 |
| SQS | < 1 milhão de requisições (camada gratuita) | ~0 |
| S3 Standard | < 1 GB | < 0,10 |
| **Total** | | **≈ 93** |

Item mais caro: EC2 dos workers (seguido de ALB e IPv4 públicos). Ideias de redução: escalar os workers
pela profundidade da fila (zero instâncias com fila vazia), instâncias Spot para o OCR (o trabalho já
tolera interrupção), Graviton (t4g), uma API só ou API Gateway + Lambda na entrada.

## 8. Alternativas descartadas (sugestões; a equipe escolhe e justifica)

1. **Chamada síncrona API → workers por REST atrás do ALB** em vez de fila: o usuário esperaria minutos,
   e uma instância que cai perde o trabalho em andamento. Com SQS, a mensagem volta sozinha.
2. **Amazon RDS (PostgreSQL Multi-AZ)** em vez de DynamoDB: custo fixo alto (~US$ 30+/mês só a instância
   Multi-AZ) e consome o crédito do Learner Lab; a unicidade do lançamento sai igual com escrita condicional.
3. **Identificar a nota pelo hash da imagem** em vez de CNPJ + número: duas fotos da mesma nota têm bytes
   diferentes e seriam lançadas duas vezes.
4. **AWS Lambda para o OCR**: exige empacotar o Tesseract numa camada/contêiner e o enunciado pede
   instâncias em duas zonas com encerramento ao vivo.
5. **Fila FIFO (exactly-once)**: deduplicação só por 5 min e vazão menor; a idempotência no registro
   cobre todos os casos.

## 9. Uso de IA

Declarar a ferramenta (ex.: Claude Code, da Anthropic) e as partes em que foi usada (código dos serviços,
template CloudFormation, scripts, gerador de notas, cliente). Lembrem: na arguição, qualquer trecho precisa
ser explicado por qualquer integrante.

## Números medidos na AWS (ensaio de 06/12/2026, 2 × t3.small para o OCR, 2 processos cada)

- [x] 300 imagens com **1** instância de OCR: **137,9 s**
- [x] 300 imagens com **2** instâncias de OCR: **67,9 s** (148 + 152 imagens), ganho de **2,03×**
- [x] OCR de uma imagem: ~0,7–1,1 s
- [x] Teste de falha: pedido de 300 imagens enviado às 14:40:46; instância `i-0d7bea1b9afe33474` (us-east-1b)
      encerrada às **14:41:01**, com 4 mensagens em processamento e 236 na fila; a instância de us-east-1a
      concluiu o pedido às **14:42:47**, com **300/300, sem duplicação**, 1 imagem reprocessada.
      **Falha → conclusão: 106 s** (pedido inteiro: 122,9 s)
- [x] Acerto do OCR em 20 notas (`cliente.py conferir`): **100%** em fornecedor, CNPJ, número, data e valor
- [ ] Repetir as medidas no dia, se quiserem números novos
- [x] Estimativa na Pricing Calculator: **US$ 87,41/mês**:
      https://calculator.aws/#/estimate?id=1588471865548c404baeafc1fce55415c2c95204
      (EC2 OCR 31,65 · IPv4 21,90 · ALB 16,66 · EC2 API 16,46 · SQS 0,40 · DynamoDB 0,26 · S3 0,08)

Problemas encontrados e corrigidos no ensaio (bom material para a seção 8 ou para a arguição):
- **Conflito de transação no DynamoDB:** as 2 APIs somavam no mesmo contador do pedido ao mesmo tempo, e o
  DynamoDB cancelava uma das transações (`TransactionConflict`). A mensagem só voltava depois de 30 s, e um
  pedido de 20 imagens levava 33 s. Com nova tentativa imediata (espera crescente e aleatória), caiu para 5,5 s.
- **Zero cortado:** com a fonte Consolas o Tesseract lia "0" como "8" ou "9" no número da nota (90% de acerto);
  trocamos a fonte do gerador. O rótulo "CNPJ" lido como "CNP)" passou a ser aceito pelo extrator.
