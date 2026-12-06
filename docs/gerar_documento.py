"""Gera docs/Documento-Arquitetura-TemaB.docx: estrutura, tabelas e números do projeto.

Os parágrafos de texto ficam MARCADOS EM AMARELO para a equipe escrever
(regra da seção 8 do enunciado: o texto do documento é da equipe).
Uso: python docs/gerar_documento.py   (requer: pip install python-docx)
"""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

AQUI = Path(__file__).parent
CALCULADORA = "https://calculator.aws/#/estimate?id=1588471865548c404baeafc1fce55415c2c95204"
AZUL = RGBColor(0x1F, 0x2A, 0x5C)

doc = Document()
for s in doc.sections:
    s.top_margin = s.bottom_margin = Cm(1.8)
    s.left_margin = s.right_margin = Cm(2)
estilo = doc.styles["Normal"]
estilo.font.name = "Calibri"
estilo.font.size = Pt(10)
estilo.paragraph_format.space_after = Pt(4)
for nome, tam in (("Heading 1", 13), ("Heading 2", 11)):
    h = doc.styles[nome]
    h.font.name = "Calibri"
    h.font.size = Pt(tam)
    h.font.color.rgb = AZUL
    h.paragraph_format.space_before = Pt(10)
    h.paragraph_format.space_after = Pt(4)


def escrever(orientacao: str):
    """Trecho que a EQUIPE deve redigir: fica destacado em amarelo."""
    p = doc.add_paragraph()
    r = p.add_run(f"[A EQUIPE ESCREVE] {orientacao}")
    r.italic = True
    r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return p


def fatos(itens):
    for t in itens:
        p = doc.add_paragraph(t, style="List Bullet")
        p.paragraph_format.space_after = Pt(1)


def sombrear(celula, cor="1F2A5C"):
    tcPr = celula._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), cor)
    tcPr.append(shd)


def tabela(cabecalho, linhas, larguras=None, tam=8.5):
    t = doc.add_table(rows=1, cols=len(cabecalho))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, c in enumerate(cabecalho):
        cel = t.rows[0].cells[i]
        cel.text = ""
        r = cel.paragraphs[0].add_run(c)
        r.bold = True
        r.font.size = Pt(tam)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        sombrear(cel)
    for linha in linhas:
        cels = t.add_row().cells
        for i, v in enumerate(linha):
            cels[i].text = ""
            negrito = isinstance(v, tuple)
            r = cels[i].paragraphs[0].add_run(v[0] if negrito else v)
            r.font.size = Pt(tam)
            r.bold = negrito
    if larguras:
        for linha in t.rows:
            for i, w in enumerate(larguras):
                linha.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ------------------------------------------------------------------ capa
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Sistemas Distribuídos e Paralelos · 2026.2 · CESUPA · Prof. Fábio Araújo")
r.font.size = Pt(9)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Documento de Arquitetura\nTema B: Leitura de notas fiscais na nuvem")
r.bold = True
r.font.size = Pt(16)
r.font.color.rgb = AZUL
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run("Equipe: Pedro [sobrenome] · Yuri [sobrenome] · João [sobrenome] · Fabio [sobrenome] · Turma [CC6MA/CC6NA]").font.size = Pt(9.5)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run(f"Repositório: [link do Git]   ·   Vídeo: [link]   ·   Estimativa de custo: {CALCULADORA}")
r.font.size = Pt(8.5)

# ------------------------------------------------------------------ 1
doc.add_heading("1. Tema", level=1)
escrever("Em 1 parágrafo: o que o sistema faz (recebe fotos de notas fiscais e devolve fornecedor, "
         "data e valor), quem usa (ex.: setor financeiro que lança notas de reembolso) e o requisito "
         "principal (carga, tempo de resposta, disponibilidade). Use os dados abaixo.")
fatos([
    "Entrada: um .zip com fotos de notas fiscais; saída: fornecedor, CNPJ, número, data e valor de cada nota.",
    "Carga mínima da demonstração: 300 imagens de notas fictícias geradas pela equipe (gerador/gerar_notas.py), "
    "com ~5% de segundas fotos da mesma nota.",
    "Resposta imediata com número de acompanhamento (HTTP 202); processamento assíncrono.",
    "Cada nota é lançada uma única vez (chave = CNPJ do emitente + número da nota).",
    "Acerto do OCR medido em amostra de 20 notas: 100% em fornecedor, CNPJ, número, data e valor.",
])

# ------------------------------------------------------------------ 2
doc.add_heading("2. Arquitetura", level=1)
doc.add_picture(str(AQUI / "diagrama.png"), width=Cm(17))
doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
cap = doc.add_paragraph("Figura 1 · Serviços, protocolo de cada seta, zona de cada instância e onde ficam os dados.")
cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
cap.runs[0].font.size = Pt(8.5)
cap.runs[0].italic = True
escrever("Explique o padrão escolhido (serviço de entrada + fila + trabalhadores) e o REQUISITO que o "
         "justifica: OCR demorado (~1 s/imagem, minutos por lote) e imagens independentes; a fila permite "
         "resposta imediata, paralelismo por consumo da mesma fila e que uma instância caia sem perder trabalho.")
fatos([
    "Região us-east-1; instâncias em us-east-1a e us-east-1b; recursos criados por CloudFormation "
    "(infra/template.yaml) via scripts/deploy.sh.",
    "Protocolos: cliente → ALB → API por HTTP REST (porta 8000); API ↔ OCR somente por filas SQS; "
    "acesso a S3, SQS e DynamoDB por HTTPS com o papel LabRole (LabInstanceProfile), sem chaves no código.",
    "Paralelismo (R2): cada instância de OCR roda 1 processo por vCPU (t3.small: 2), 1 imagem por processo, "
    "e as instâncias consomem a mesma fila.",
])
doc.add_heading("Tempo da carga mínima (R2)", level=2)
tabela(["Instâncias de OCR", "300 imagens", "Observação"], [
    ["1 (2 processos)", "137,9 s", "medido em 06/12/2026"],
    ["2 (4 processos)", "67,9 s", "148 + 152 imagens; ganho de 2,03×"],
], [4, 3, 9])

# ------------------------------------------------------------------ 3
doc.add_heading("3. Serviços", level=1)
tabela(["Serviço", "O que faz", "Dados que possui", "Como é chamado", "Cópias e zonas"], [
    [("Entrada (API)",), "Recebe o .zip, grava imagens, enfileira 1 mensagem por imagem e devolve o pedido_id; "
     "consome os resultados e lança cada nota uma vez; consultas de situação e relatório mensal",
     "S3 imagens; DynamoDB pedidos, itens, lancamentos",
     "HTTP REST via ALB: POST /pedidos, GET /pedidos/{id}, GET /relatorios/{mes}, GET /saude; lê a fila resultados",
     "2 × t3.micro (ASG), us-east-1a e us-east-1b, atrás do ALB com health check /saude"],
    [("Trabalho (OCR)",), "Retira mensagens da fila ocr, baixa a imagem, roda o Tesseract, extrai os campos "
     "e publica o resultado", "S3 textos (texto bruto lido)",
     "Mensagens SQS na fila ocr (sem porta aberta)",
     "2 × t3.small (ASG), us-east-1a e us-east-1b; 2 processos cada"],
], [2.4, 4.6, 3, 3.8, 3.4])
escrever("1 a 2 frases: por que o OCR não grava direto nas tabelas (cada serviço é dono dos seus dados; "
         "quem decide se a nota é nova ou repetida é o serviço de entrada).")

# ------------------------------------------------------------------ 4
doc.add_heading("4. Comunicação", level=1)
tabela(["Chamada remota", "Prazo de espera", "Tentativas", "Espera entre elas", "Como o efeito duplicado é evitado"], [
    ["Cliente → API POST /pedidos", "3 s conexão / 120 s leitura", "até 4 novas", "1, 2, 4, 8 s",
     "Cabeçalho Idempotency-Key (padrão: SHA-256 do .zip); pedido_id derivado da chave; put condicional "
     "attribute_not_exists → repetição devolve o mesmo pedido (HTTP 200, repetido=true) e não enfileira"],
    ["Cliente → API GET", "3 s / 60 s", "até 4", "1, 2, 4, 8 s", "Leitura: pode repetir sem dano"],
    ["API → S3 PutObject (imagem)", "2 s / 10 s", "até 4", "exponencial com jitter", "Mesma chave pedidos/{id}/{arquivo}: sobrescreve igual"],
    ["API → SQS SendMessageBatch", "2 s / 10 s", "4 + reenvio só das recusadas (5×)", "0,2·2ⁿ s", "Mensagem repetida gera resultado repetido, descartado no registro"],
    ["OCR → SQS ReceiveMessage", "2 s / 30 s (long polling 20 s)", "até 4", "exponencial", "—"],
    ["OCR → SQS ChangeVisibility (a cada 10 s)", "2 s / 10 s", "até 4", "exponencial", "Idempotente: define o prazo, não soma"],
    ["OCR → S3 Get/Put (texto)", "2 s / 10 s", "até 4", "exponencial", "Mesma chave {pedido}/{imagem}.txt"],
    ["OCR → Tesseract (local)", "60 s por imagem", "mensagem volta à fila; 4ª tentativa publica FALHA; DLQ após 5", "visibilidade 30 s", "—"],
    ["OCR → SQS SendMessage (resultado)", "2 s / 10 s", "até 4", "exponencial", "Resultado repetido descartado na API"],
    ["API → DynamoDB (registro)", "2 s / 10 s", "até 4 + até 6 em conflito de transação", "exponencial; conflito: 0,05·2ⁿ s aleatório",
     "TransactWriteItems: grava o item SÓ se não existe E soma 1 no contador, juntos; lançamento com put condicional por CNPJ+número"],
], [3.4, 2.4, 2.6, 2.4, 6.4], tam=7.5)
fatos(["Prazos e tentativas da AWS: botocore Config(connect_timeout=2, read_timeout=10, retries max_attempts=4, "
       "mode=standard) em servicos/entrada/app.py e servicos/ocr-worker/worker.py; cliente: urllib3 Retry "
       "(backoff_factor=1, inclusive POST) em cliente/cliente.py."])
escrever("Opcional, 2 a 3 frases: o problema encontrado no teste (conflito de transação entre as 2 APIs atrasava "
         "o pedido em ~30 s) e a correção (nova tentativa imediata com espera crescente): 33 s → 5,5 s.")

# ------------------------------------------------------------------ 5
doc.add_heading("5. Dados e consistência", level=1)
tabela(["Dado", "Onde fica", "Quem escreve", "Quem lê", "Cópia", "Pode vir desatualizado?"], [
    ["Imagens das notas", "S3 imagens", "Entrada", "OCR", "S3, ≥3 zonas", "Não (S3 tem leitura forte após escrita)"],
    ["Texto bruto do OCR", "S3 textos", "OCR", "Equipe (auditoria)", "S3, ≥3 zonas", "Não"],
    ["Mensagem de imagem", "SQS ocr (+DLQ)", "Entrada", "OCR", "SQS, várias zonas", "Entrega ao menos uma vez → tratada por idempotência"],
    ["Mensagem de resultado", "SQS resultados (+DLQ)", "OCR", "Entrada", "SQS, várias zonas", "Idem"],
    ["Situação do pedido", "DynamoDB pedidos", "Entrada", "Entrada (GET /pedidos)", "DynamoDB, 3 zonas", "Não: ConsistentRead=True (vai à réplica líder)"],
    ["Resultado de cada imagem", "DynamoDB itens", "Entrada", "Entrada", "DynamoDB, 3 zonas", "Não: Query com ConsistentRead=True"],
    [("Registro de lançamento (nota lançada 1 vez)",), "DynamoDB lancamentos", "Entrada", "Entrada", "DynamoDB, 3 zonas",
     "Não: escrita condicional + GetItem com leitura forte"],
    [("Relatório mensal de gastos",), "GSI por_mes + cache na API", "(derivado)", "Entrada (GET /relatorios)", "DynamoDB, 3 zonas",
     "Sim, até ~31 s: GSI é eventualmente consistente + cache de 30 s (informado na resposta)"],
], [3, 2.8, 1.8, 2.6, 2.3, 4.7], tam=7.5)
escrever("1 a 2 frases: no DynamoDB, 'ir ao primário' é usar ConsistentRead=True; o índice GSI não aceita "
         "leitura forte, por isso o relatório pode atrasar, o que é aceitável para um relatório mensal.")

# ------------------------------------------------------------------ 6
doc.add_heading("6. Falhas", level=1)
tabela(["O que falha", "O que o usuário percebe", "O que a arquitetura faz", "Recuperação medida"], [
    [("Instância de OCR encerrada com pedido em andamento",), "O pedido continua; o progresso desacelera",
     "O batimento para; a mensagem volta à fila em ≤30 s e a outra instância processa; o ASG cria uma substituta",
     "55 s da falha à conclusão (16:03:41 → 16:04:35); 300/300, sem duplicação, 2 reprocessadas. Ensaio anterior: 106 s"],
    ["OCR morre após publicar e antes de apagar a mensagem", "Nada", "Imagem refeita; resultado repetido descartado (transação condicional)", "—"],
    ["Instância da API encerrada", "Requisição em andamento falha; o cliente repete", "ALB tira a instância após 2 health checks (~20 s); ASG substitui", "[medir, opcional]"],
    ["API cai no meio do POST", "Erro; cliente repete com a mesma chave", "API vê RECEBENDO e republica (idempotente)", "imediato após a repetição"],
    ["Zona us-east-1a inteira fora", "Metade da capacidade", "A outra zona segue atendendo; ASG recria na zona disponível", "—"],
    ["Imagem ilegível / Tesseract travado", "Item fica FALHA ou REVISAR", "Prazo de 60 s; 4 tentativas; depois resultado FALHA; DLQ", "—"],
], [3.6, 3.2, 5.6, 4.6], tam=7.5)

# ------------------------------------------------------------------ 7
doc.add_heading("7. Custo", level=1)
tabela(["Recurso", "Configuração", "US$/mês"], [
    [("EC2 · serviço de trabalho (OCR)",), "2 × t3.small sob demanda, 730 h, EBS gp3 8 GB cada", ("31,65",)],
    ["VPC · IPv4 públicos", "6 endereços em uso (4 instâncias + 2 do ALB)", "21,90"],
    ["Elastic Load Balancing", "1 Application Load Balancer, uso mínimo de LCU", "16,66"],
    ["EC2 · serviço de entrada (API)", "2 × t3.micro sob demanda, 730 h, EBS gp3 8 GB cada", "16,46"],
    ["SQS", "1 milhão de requisições/mês (long polling dos 6 consumidores)", "0,40"],
    ["DynamoDB", "Sob demanda, 1 GB, 10 mil escritas (50% transacionais) e 10 mil leituras (80% fortes)", "0,26"],
    ["S3", "Standard, 1 GB, 10 mil PUT e 10 mil GET", "0,08"],
    [("Total",), "Estimativa na AWS Pricing Calculator (link na capa)", ("87,41",)],
], [4.6, 9.6, 2.2], tam=8)
escrever("Diga o item mais caro (instâncias de OCR, seguidas dos IPv4 públicos e do ALB) e o que a equipe mudaria "
         "para reduzir. Ideias: escalar os workers pela profundidade da fila (zero com fila vazia), "
         "instâncias Spot no OCR, Graviton (t4g), sub-redes privadas sem IPv4 público, uma única API.")

# ------------------------------------------------------------------ 8
doc.add_heading("8. Alternativas descartadas", level=1)
tabela(["Decisão", "Alternativa descartada", "Motivo do descarte"], [
    ["Fila SQS entre API e OCR", "API chamando os workers por REST atrás do ALB", "Usuário esperaria minutos; instância que cai leva o trabalho junto"],
    ["DynamoDB", "RDS PostgreSQL Multi-AZ", "Custo fixo alto para o crédito do Learner Lab; unicidade sai igual com escrita condicional"],
    ["Identificar a nota por CNPJ + número", "Hash dos bytes da imagem", "Duas fotos da mesma nota têm bytes diferentes e seriam lançadas duas vezes"],
    ["EC2 com Tesseract instalado", "AWS Lambda", "Exige empacotar o Tesseract; o teste pede instância encerrada ao vivo em 2 zonas"],
    ["Fila Standard + idempotência", "Fila FIFO (exactly-once)", "Deduplicação só por 5 min e vazão menor; a idempotência cobre todos os casos"],
], [4, 4.6, 8.4], tam=8)
escrever("Escolham pelo menos duas linhas acima (ou outras decisões da equipe) e expliquem com as próprias palavras.")

# ------------------------------------------------------------------ 9
doc.add_heading("9. Uso de IA", level=1)
escrever("Confirme e ajuste: Ferramenta: Claude Code (Anthropic). Partes em que foi usada: código dos serviços "
         "(servicos/entrada/app.py, servicos/ocr-worker/worker.py e extrator.py), template CloudFormation "
         "(infra/template.yaml), scripts (scripts/*.sh), gerador de notas (gerador/gerar_notas.py), cliente de "
         "teste (cliente/cliente.py), diagrama e o esqueleto/tabelas deste documento. Diga também o que a "
         "equipe fez: escolhas, testes na AWS, medições, revisão do código e o texto do documento.")

saida = AQUI / "Documento-Arquitetura-TemaB.docx"
doc.save(saida)
print(f"gerado: {saida}")
