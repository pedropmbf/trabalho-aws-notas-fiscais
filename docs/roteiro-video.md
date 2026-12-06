# Roteiro do vídeo (10:00) · Tema B: Leitura de notas fiscais

Fluxo: Pedro grava a tela **sem áudio** no OBS → sobe o vídeo no **Google Vids** → cada integrante grava a
própria narração por cima, no trecho dele. Cada integrante fala **2 min 30 s** no total. A ordem das partes é
a exigida no enunciado. Detalhes da gravação muda e do Vids no fim deste arquivo.

## Montagem final no Google Vids (vídeos já cortados em `C:\Users\pedro\Videos\`)

| Tempo no vídeo final | Arquivo na tela | Quem narra | Fala (seção abaixo) |
|---|---|---|---|
| 0:00 – 1:00 | `video-A-implantacao.mp4` | **Pedro** | Abertura e implantação |
| 1:00 – 3:00 | `diagrama.png` | **Yuri** | Arquitetura |
| 3:00 – 5:00 | `video-B` de 0:00 a 2:00 | **João** | Comunicação |
| 5:00 – 6:31 | `video-B` de 2:00 a 3:31 | **Fabio** | Dados e consistência |
| 6:31 – 8:01 | `video-C` de 0:00 a 1:30 (falha em 0:47) | **Pedro** | Falha: disparo |
| 8:01 – 8:31 | `video-C` de 1:30 a 2:00 | **João** | Falha: por que não perde nem duplica |
| 8:31 – 8:55 | `video-C` de 2:00 a 2:24 | **Fabio** | Falha: resultado |
| 8:55 – 9:25 | print da calculadora | **Yuri** | Custo |
| 9:25 – 9:55 | calculadora → diagrama | **Fabio** | Redução de custo e encerramento |

Cada um narra 2 min 30 s (Fabio, 2 min 25 s). No `video-B`, o relatório mensal aparece em 1:39, antes do
DynamoDB (1:56) e do S3 (2:36): o Fabio pode começar pela frase do relatório.

## Roteiro original (planejamento)

| Tempo | Parte | Quem fala | O que aparece na tela |
|---|---|---|---|
| 0:00 – 1:00 | Abertura + Implantação | **Pedro** | Terminal com o `deploy.sh` → console do CloudFormation |
| 1:00 – 3:00 | Arquitetura | **Yuri** | Diagrama |
| 3:00 – 5:00 | Comunicação | **João** | Terminal (envio + repetição) → código |
| 5:00 – 6:30 | Dados e consistência | **Fabio** | Console DynamoDB / S3 → terminal (relatório) |
| 6:30 – 8:00 | Falha: disparo | **Pedro** | 2 terminais: pedido de 300 notas + `falha.sh` |
| 8:00 – 8:30 | Falha: por que não perde nem duplica | **João** | Terminal acompanhando o pedido |
| 8:30 – 9:00 | Falha: resultado e tempo medido | **Fabio** | Terminal com CONCLUIDO + horários |
| 9:00 – 9:30 | Custo: total e item mais caro | **Yuri** | Pricing Calculator |
| 9:30 – 10:00 | Custo: como reduzir + encerramento | **Fabio** | Pricing Calculator → diagrama |

Ritmo: as falas foram escritas para ~130 palavras por minuto, com folga para as pausas da demonstração.
Leiam em voz alta cronometrando uma vez antes de gravar.

---

## 0:00 – 1:00 · PEDRO · Abertura e implantação

**[TELA: terminal Git Bash com a saída completa do `./scripts/deploy.sh` rodado antes da gravação, horários visíveis]**

> Olá, nós somos Pedro, Yuri, João e Fabio, e este é o nosso projeto de Sistemas Distribuídos, tema B: leitura de notas fiscais na nuvem. O sistema recebe fotos de notas fiscais e devolve o fornecedor, a data e o valor de cada uma, usando o Tesseract para fazer o reconhecimento de texto em paralelo.
>
> Tudo o que está rodando foi criado por este script, o `deploy.sh`, sem nenhum passo manual no console.

**[TELA: console da AWS → CloudFormation → pilha `notas-ocr` → aba *Events* ou *Resources*, com horário]**

> Aqui está a pilha `notas-ocr`, criada hoje às 14 horas e 10 minutos, horário de Brasília (na tela aparece 17:10, que é o horário UTC). Ela tem as filas SQS, as tabelas do DynamoDB, os buckets do S3, o balanceador de carga e os dois grupos de instâncias. Se precisarmos recriar tudo numa nova sessão do Learner Lab, basta rodar o script de novo.

---

## 1:00 – 3:00 · YURI · Arquitetura

**[TELA: diagrama (`docs/diagrama.mmd` exportado em PNG)]**

> O padrão que escolhemos foi serviço de entrada, fila e trabalhadores.
>
> O requisito que levou a essa escolha é o tempo de processamento: o OCR leva cerca de um segundo por imagem, então 300 notas levam minutos. Com a fila, a API responde na hora com um número de acompanhamento, e os trabalhadores puxam as imagens no ritmo deles.
>
> São dois serviços. O primeiro é o serviço de entrada, uma API REST com duas instâncias, uma em cada zona de disponibilidade, us-east-1a e us-east-1b, atrás de um balanceador de carga com verificação de saúde. Ela recebe o arquivo zip com as fotos, guarda as imagens no S3 e coloca uma mensagem por imagem na fila SQS de OCR. Ela também é a dona das tabelas do DynamoDB: pedidos, itens e lançamentos.
>
> O segundo é o serviço de trabalho, o OCR, também com duas instâncias em duas zonas. Cada instância roda um processo por núcleo, e cada processo trata uma imagem por vez com o Tesseract. Esse é o paralelismo: processos dentro da instância e instâncias consumindo a mesma fila. O resultado volta por uma segunda fila, e quem decide se a nota é nova ou repetida é o serviço de entrada, porque cada serviço é dono dos seus dados.
>
> Medimos o ganho: as 300 notas levaram 138 segundos com uma instância de OCR e 68 segundos com duas, praticamente o dobro de velocidade.
>
> A alternativa que descartamos foi a API chamar os trabalhadores diretamente por REST: o usuário ficaria minutos esperando a resposta, e uma instância que cai levaria o trabalho junto.

---

## 3:00 – 5:00 · JOÃO · Comunicação

**[TELA: terminal. Pedro roda:]**
```bash
python cliente/cliente.py enviar dados/amostra20.zip --chave video-1 --acompanhar
```

> Agora vamos ver uma requisição atravessando os serviços. O cliente envia um zip com 20 notas para o balanceador. Vejam a resposta: HTTP 202, com o número do pedido e a instância da API que atendeu, com a zona dela.
>
> Agora o acompanhamento: as imagens estão sendo processadas pelas duas instâncias de OCR, cada uma numa zona, e a contagem de cada uma aparece aqui. Em poucos segundos o pedido fica concluído, com as notas lançadas.

**[Pedro roda o MESMO comando de novo:]**
```bash
python cliente/cliente.py enviar dados/amostra20.zip --chave video-1
```

> Agora repetimos exatamente a mesma requisição. A resposta é HTTP 200, o mesmo número de pedido e "repetido: true". Nenhuma imagem foi para a fila de novo. Isso funciona porque cada envio leva uma chave de idempotência no cabeçalho, e a API grava o pedido com uma escrita condicional no DynamoDB: só grava se ainda não existir.

**[TELA: VS Code em `servicos/entrada/app.py`, no `CFG = Config(...)` e depois em `registrar_resultado`]**

> Toda chamada remota tem prazo de espera e novas tentativas. Aqui na configuração: dois segundos para conectar, dez para ler e até quatro tentativas com espera exponencial. O cliente faz o mesmo com espera de 1, 2, 4 e 8 segundos.
>
> E o resultado do OCR também pode chegar repetido, porque o SQS entrega pelo menos uma vez. Por isso o registro usa uma transação: grava o item só se ele não existe e soma um no contador do pedido. Ou acontecem as duas coisas ou nenhuma, então nada é contado em dobro.

---

## 5:00 – 6:30 · FABIO · Dados e consistência

**[TELA: console → DynamoDB → Tables → as 3 tabelas `notas-ocr-…` → abrir `TabelaLancamentos` → *Explore items*]**

> Os dados ficam em serviços gerenciados. No DynamoDB temos três tabelas: pedidos, itens e lançamentos. O DynamoDB guarda automaticamente três cópias de cada tabela, em três zonas de disponibilidade diferentes. No S3 ficam as imagens e os textos lidos, também com cópias em várias zonas.

**[TELA: itens da tabela de lançamentos, mostrando a chave CNPJ-número]**

> Esta é a tabela de lançamentos. A chave de cada nota é o CNPJ do emitente mais o número da nota. Se a mesma nota é fotografada duas vezes, a segunda foto tem bytes diferentes mas a mesma chave, e o sistema marca como duplicada. Esse dado precisa sempre da versão mais recente, então a gravação é condicional e a leitura usa leitura fortemente consistente, que no DynamoDB é o equivalente a ir ao primário. O mesmo vale para a situação do pedido.

**[TELA: terminal. Pedro roda:]**
```bash
python cliente/cliente.py relatorio 2026-11
```

> Já o relatório mensal de gastos pode vir desatualizado: ele lê um índice secundário, que é eventualmente consistente, e fica 30 segundos em cache na API. A própria resposta informa isso: pode estar desatualizado em até 31 segundos. Para um relatório do mês, isso não é problema.

---

## 6:30 – 8:00 · PEDRO · Falha: disparo

**[TELA: dois terminais lado a lado. No terminal 1, Pedro roda:]**
```bash
python cliente/cliente.py enviar dados/notas.zip --chave video-falha --acompanhar
```

> Agora o teste de falha. Estamos enviando as 300 notas, um pedido que leva mais de um minuto. Vejam as duas instâncias de OCR trabalhando ao mesmo tempo.

**[Uns 15 segundos depois, no terminal 2:]**
```bash
./scripts/falha.sh
```

> Com o pedido em andamento, vou encerrar uma das instâncias de OCR pela AWS CLI. O script mostra quantas mensagens estão na fila e quantas estão sendo processadas neste momento, e encerra a instância. A instância da zona us-east-1b foi encerrada às 16 horas, 3 minutos e 41 segundos, com 4 imagens em processamento e 148 na fila.

**[TELA: terminal 1, acompanhando]**

> Reparem na contagem da instância encerrada: ela parou de subir. A outra instância continua pegando as imagens da fila sozinha, e o pedido segue avançando.

---

## 8:00 – 8:30 · JOÃO · Falha: por que não perde nem duplica

**[TELA: terminal 1 continua acompanhando]**

> E as imagens que a instância estava lendo quando morreu? A mensagem só é apagada da fila depois que o resultado é publicado. Enquanto processa, o trabalhador renova o prazo da mensagem a cada dez segundos. Quando a instância morre, ninguém renova, e em no máximo 30 segundos a mensagem volta para a fila e a outra instância processa. É o campo "reprocessadas" que aparece aqui.

---

## 8:30 – 9:00 · FABIO · Falha: resultado

**[TELA: terminal 1 com a linha CONCLUIDO e o horário de conclusão]**

> O pedido foi concluído às 16 horas, 4 minutos e 35 segundos: trezentas de trezentas notas, sem nenhuma contada duas vezes, e duas imagens reprocessadas. A instância encerrada parou em 89 imagens e a outra fez as 211 restantes. A falha foi às 16:03:41, então o tempo entre a falha e a conclusão foi de 55 segundos. E o grupo de auto scaling já está criando uma instância nova para repor a que caiu.

> Os horários entre colchetes são lidos **do vídeo gravado**, antes de gravar a narração: pause no
> momento da falha e no CONCLUIDO, anote os dois horários e calcule a diferença.

---

## 9:00 – 9:30 · YURI · Custo

**[TELA: AWS Pricing Calculator com a estimativa salva]**

> A estimativa mensal, feita na calculadora de preços da AWS com a solução ligada o mês inteiro, ficou em cerca de 87 dólares. O item mais caro são as duas instâncias de OCR, seguidas pelo balanceador de carga e pelos endereços IP públicos. O DynamoDB, o SQS e o S3 saem praticamente de graça nesse volume, porque são cobrados por uso.

## 9:30 – 10:00 · FABIO · Redução de custo e encerramento

**[TELA: calculadora → volta ao diagrama no final]**

> Para reduzir, escalaríamos os trabalhadores pelo tamanho da fila, deixando zero instâncias quando não há pedidos, e usaríamos instâncias Spot no OCR, que já tolera uma instância ser interrompida. No Learner Lab, removemos tudo com o `destruir.sh` ao final de cada sessão. Esse foi o nosso projeto. Obrigado!

---

# Preparação no dia da gravação

## Antes de abrir o OBS (≈ 15 min)

1. Learner Lab: **Start Lab**, bolinha verde; copiar as credenciais novas para `~/.aws/credentials`.
2. Se a pilha antiga ainda existir: `./scripts/destruir.sh` (para os dados começarem limpos).
3. `./scripts/deploy.sh`. **Não feche esse terminal**: a saída dele aparece em 0:00.
4. Esperar ~4 min e testar fora da gravação: `./scripts/situacao.sh` (2 APIs Healthy, 2 workers InService).
   Aquecer com um pedido descartável: `python cliente/cliente.py enviar dados/amostra20.zip --chave aquece`.
   Esse aquecimento lança as 20 notas da amostra; por isso a demonstração da comunicação vai mostrá-las como
   "duplicadas". Para mostrar "lançadas", gere uma amostra diferente:
   `python gerador/gerar_notas.py --quantidade 20 --saida dados/video --semente 7` e use `dados/video/notas.zip` em 3:00.
5. `export PYTHONIOENCODING=utf-8` nos dois terminais (acentos corretos no Git Bash).
6. Deixar os comandos digitados no histórico (seta para cima) para não perder tempo digitando.
7. Exportar o diagrama: cole `docs/diagrama.mmd` em https://mermaid.live e baixe o PNG.
8. Deixar abertas no navegador: CloudFormation (pilha), DynamoDB (tabelas), S3, Pricing Calculator.

## OBS: gravação MUDA

- **Tirar o áudio:** no *Mixer de áudio* do OBS, clique no alto-falante de **Áudio da área de trabalho** e de
  **Mic/Aux** (ficam vermelhos). Confirme depois: o MP4 gravado não pode ter som nenhum.
  Alternativa: *Configurações → Áudio* → coloque os dois dispositivos como **Desativado**.
- **Fonte:** *Captura de tela* (monitor inteiro), com o **relógio da barra de tarefas visível** o tempo todo:
  é a prova de que a demonstração é real e sem cortes.
- **Configuração:** *Configurações → Saída*: formato **MP4** (ou MKV e depois *Arquivo → Remuxar gravações*),
  1920×1080, 30 fps.
- **Fonte do terminal grande** (Ctrl + roda do mouse) para ficar legível no vídeo.

### Como gravar no ritmo certo sem som

A narração vai ser encaixada depois, então **a tela precisa ficar parada o tempo da fala**. Pedro grava com
este roteiro aberto no celular e **lê as falas em voz baixa (ou mentalmente)** enquanto opera: assim cada
tela fica o tempo certo. Não precisa ser perfeito: no Vids dá para cortar sobras e congelar trechos.

Dica: em vez de gravar 2 minutos do diagrama parado (1:00–3:00) e da calculadora (9:00–10:00), dá para
**inserir as imagens direto no Vids** (PNG do diagrama e print da calculadora) e gravar no OBS só o que é
demonstração. Grave então em 3 blocos:

| Bloco no OBS | Conteúdo | Vira no vídeo |
|---|---|---|
| A | Saída do `deploy.sh` + pilha no CloudFormation (≈1 min) | 0:00 – 1:00 |
| *(imagem no Vids)* | Diagrama | 1:00 – 3:00 |
| B | Comunicação + Dados (≈3 min 30 s) | 3:00 – 6:30 |
| C | Teste de falha inteiro, **sem nenhum corte** (≈2 min 30 s) | 6:30 – 9:00 |
| *(imagem no Vids)* | Calculadora de preços | 9:00 – 10:00 |

**O bloco C não pode ter corte nem aceleração**: o enunciado exige ver a instância encerrada com o pedido
em andamento e o pedido terminando na outra. Se o pedido terminar antes de 9:00, segure a tela no
CONCLUIDO; se passar, a fala de 8:30 começa um pouco depois (o Vids permite mover a narração).

## Google Vids: narração por cima

1. Em vids.google.com, crie um vídeo em branco e **compartilhe como Editor** com Yuri, João e Fabio
   (cada um grava a própria voz, do próprio computador).
2. Faça o upload dos blocos A, B e C (e das imagens do diagrama e da calculadora) e monte a sequência
   da tabela acima na linha do tempo.
3. Assista uma vez, anote os horários da falha e da conclusão (seção 8:30) e preencha os
   **[colchetes]** das falas.
4. Cada integrante posiciona o cursor no início do seu trecho e usa a **gravação de narração/voz** do Vids,
   lendo a fala deste roteiro. Gravem com fone e microfone perto da boca, em lugar silencioso.
5. Ajuste o encaixe: se a fala ficar maior que a cena, estenda a imagem ou corte sobra de outro trecho
   (nunca dentro do bloco C).
6. Confira o tempo total (≤ 10 min; mais de 2 min acima zera o item de tempo) e baixe em **MP4**.

## Depois da gravação

`./scripts/destruir.sh`
