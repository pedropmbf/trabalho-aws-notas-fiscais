"""Serviço de entrada: API REST de leitura de notas fiscais.

Responsabilidades (nenhum outro serviço faz isto):
- receber o pedido (um .zip com fotos de notas), guardar as imagens no S3,
  pôr uma mensagem por imagem na fila de OCR e devolver o número do pedido;
- consumir a fila de resultados e LANÇAR cada nota uma única vez;
- responder a situação do pedido e o relatório mensal de gastos.

Dados que este serviço possui: bucket de imagens e as tabelas
pedidos, itens e lancamentos (DynamoDB).
"""
import hashlib
import io
import json
import logging
import os
import random
import re
import threading
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import FastAPI, File, Header, HTTPException, Response, UploadFile

REGIAO = os.environ.get("AWS_REGION", "us-east-1")
BUCKET_IMAGENS = os.environ["BUCKET_IMAGENS"]
FILA_OCR = os.environ["FILA_OCR_URL"]
FILA_RESULTADOS = os.environ["FILA_RESULTADOS_URL"]
TAB_PEDIDOS = os.environ["TABELA_PEDIDOS"]
TAB_ITENS = os.environ["TABELA_ITENS"]
TAB_LANCAMENTOS = os.environ["TABELA_LANCAMENTOS"]
INSTANCIA = os.environ.get("INSTANCE_ID", "local")
ZONA = os.environ.get("AZ", "local")
CACHE_RELATORIO_S = int(os.environ.get("CACHE_RELATORIO_S", "30"))
CONSUMIR_RESULTADOS = os.environ.get("CONSUMIR_RESULTADOS", "1") == "1"

# R3: prazo de espera e até 4 tentativas com espera crescente (backoff
# exponencial com jitter do modo "standard" do botocore) em toda chamada à AWS.
CFG = Config(region_name=REGIAO, connect_timeout=2, read_timeout=10,
             retries={"max_attempts": 4, "mode": "standard"})
CFG_POLL = Config(region_name=REGIAO, connect_timeout=2, read_timeout=30,
                  retries={"max_attempts": 4, "mode": "standard"})

s3 = boto3.client("s3", config=CFG)
sqs = boto3.client("sqs", config=CFG)
sqs_poll = boto3.client("sqs", config=CFG_POLL)
ddb_cliente = boto3.client("dynamodb", config=CFG)
ddb = boto3.resource("dynamodb", config=CFG)
pedidos = ddb.Table(TAB_PEDIDOS)
itens = ddb.Table(TAB_ITENS)
lancamentos = ddb.Table(TAB_LANCAMENTOS)
serializar = TypeSerializer().serialize

log = logging.getLogger("entrada")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

EXTENSOES = (".jpg", ".jpeg", ".png")
NOMES_ATRIBUTOS = {"#st": "status", "#t": "total", "#p": "processadas"}


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def condicao_falhou(e: ClientError) -> bool:
    return e.response["Error"]["Code"] == "ConditionalCheckFailedException"


# ---------------------------------------------------------------- pedidos


def ler_zip(dados: bytes) -> list[tuple[str, str, bytes]]:
    """Devolve (imagem_id, nome_arquivo, bytes) de cada imagem do .zip."""
    try:
        arquivo = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile:
        raise HTTPException(400, "o arquivo enviado não é um .zip válido")
    imagens = []
    for info in arquivo.infolist():
        nome = os.path.basename(info.filename)
        if info.is_dir() or nome.startswith(".") or "__MACOSX" in info.filename:
            continue
        if not nome.lower().endswith(EXTENSOES):
            continue
        imagem_id = re.sub(r"[^A-Za-z0-9_-]", "_", os.path.splitext(nome)[0])
        imagens.append((imagem_id, nome, arquivo.read(info)))
    ids = [i for i, _, _ in imagens]
    if len(ids) != len(set(ids)):
        raise HTTPException(400, "há imagens com o mesmo nome no .zip")
    return imagens


def enviar_lote_sqs(entradas: list[dict]) -> None:
    """send_message_batch pode aceitar parte do lote e recusar parte:
    reenviamos só as recusadas, com espera crescente."""
    pendentes = entradas
    for tentativa in range(5):
        resp = sqs.send_message_batch(QueueUrl=FILA_OCR, Entries=pendentes)
        falhas = {f["Id"] for f in resp.get("Failed", [])}
        if not falhas:
            return
        pendentes = [e for e in pendentes if e["Id"] in falhas]
        time.sleep(0.2 * 2 ** tentativa)
    raise RuntimeError(f"{len(pendentes)} mensagens não entraram na fila")


def publicar_imagens(pedido_id: str, imagens: list[tuple[str, str, bytes]]) -> None:
    """Grava as imagens no S3 e põe uma mensagem por imagem na fila de OCR.
    Pode ser repetido sem dano: a chave no S3 é a mesma e um resultado
    repetido é descartado ao ser registrado (ver registrar_resultado)."""

    def subir(item):
        imagem_id, nome, dados = item
        chave = f"pedidos/{pedido_id}/{nome}"
        s3.put_object(Bucket=BUCKET_IMAGENS, Key=chave, Body=dados)
        return {"MessageBody": json.dumps({"pedido_id": pedido_id, "imagem_id": imagem_id,
                                           "bucket": BUCKET_IMAGENS, "chave": chave})}

    with ThreadPoolExecutor(max_workers=16) as pool:
        mensagens = list(pool.map(subir, imagens))
    for i in range(0, len(mensagens), 10):  # o SQS aceita até 10 por lote
        lote = [dict(m, Id=f"m{j}") for j, m in enumerate(mensagens[i:i + 10])]
        enviar_lote_sqs(lote)


def resumo_pedido(p: dict) -> dict:
    return {k: (int(v) if isinstance(v, Decimal) else v) for k, v in p.items()}


def criar_pedido(dados: bytes, chave_idempotencia: str | None, response: Response) -> dict:
    # A chave de idempotência vem no cabeçalho; sem ela, usamos o hash do
    # arquivo: o mesmo .zip enviado de novo cai no mesmo pedido.
    chave = chave_idempotencia or hashlib.sha256(dados).hexdigest()
    pedido_id = hashlib.sha256(f"pedido:{chave}".encode()).hexdigest()[:16]
    imagens = ler_zip(dados)
    if not imagens:
        raise HTTPException(400, "nenhuma imagem .jpg/.png no .zip")

    try:
        pedidos.put_item(
            Item={"pedido_id": pedido_id, "status": "RECEBENDO", "total": len(imagens),
                  "processadas": 0, "lancadas": 0, "duplicadas": 0, "revisar": 0,
                  "falhas": 0, "criado_em": agora_iso(), "recebido_por": INSTANCIA},
            ConditionExpression="attribute_not_exists(pedido_id)")
    except ClientError as e:
        if not condicao_falhou(e):
            raise
        # Pedido repetido. Leitura forte: precisamos da versão mais recente.
        atual = pedidos.get_item(Key={"pedido_id": pedido_id}, ConsistentRead=True)["Item"]
        if atual["status"] != "RECEBENDO":
            response.status_code = 200
            return {"pedido_id": pedido_id, "repetido": True, **resumo_pedido(atual)}
        # O envio anterior caiu no meio da publicação: refazemos (é idempotente).
        log.info("pedido %s repetido enquanto RECEBENDO: republicando", pedido_id)

    publicar_imagens(pedido_id, imagens)
    try:
        pedidos.update_item(
            Key={"pedido_id": pedido_id},
            UpdateExpression="SET #st = :proc, enfileirado_em = :agora",
            ConditionExpression="#st = :rec",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={":proc": "PROCESSANDO", ":rec": "RECEBENDO",
                                       ":agora": agora_iso()})
    except ClientError as e:
        if not condicao_falhou(e):
            raise
    return {"pedido_id": pedido_id, "repetido": False, "total": len(imagens),
            "status": "PROCESSANDO", "acompanhar": f"/pedidos/{pedido_id}"}


# ------------------------------------------------------------- resultados


def chave_da_nota(campos: dict) -> str:
    """Identidade da nota fiscal: CNPJ do emitente + número da nota.
    Duas fotos da mesma nota têm bytes diferentes, mas a mesma chave."""
    return f"{campos['cnpj']}-{int(campos['numero'])}"


def lancar_nota(chave: str, pedido_id: str, imagem_id: str, campos: dict) -> str:
    """Registra a nota uma única vez (escrita condicional no DynamoDB).
    Devolve LANCADA ou DUPLICADA."""
    dia, mes, ano = campos["data"].split("/")
    try:
        lancamentos.put_item(
            Item={"chave": chave, "mes": f"{ano}-{mes}", "pedido_id": pedido_id,
                  "imagem_id": imagem_id, "fornecedor": campos["fornecedor"],
                  "cnpj": campos["cnpj"], "numero": campos["numero"],
                  "data": campos["data"], "valor": Decimal(campos["valor"]),
                  "lancado_em": agora_iso()},
            ConditionExpression="attribute_not_exists(chave)")
        return "LANCADA"
    except ClientError as e:
        if not condicao_falhou(e):
            raise
    existente = lancamentos.get_item(Key={"chave": chave}, ConsistentRead=True)["Item"]
    # Se o lançamento existente é desta mesma imagem, é uma repetição do nosso
    # próprio resultado (ex.: a mensagem chegou duas vezes): continua LANCADA.
    if existente["pedido_id"] == pedido_id and existente["imagem_id"] == imagem_id:
        return "LANCADA"
    return "DUPLICADA"


MAX_TENTATIVAS_TRANSACAO = 6

CONTADOR = {"LANCADA": "lancadas", "DUPLICADA": "duplicadas",
            "REVISAR": "revisar", "FALHA": "falhas"}


def registrar_resultado(r: dict) -> bool:
    """Aplica um resultado vindo do OCR. Devolve False se era repetido."""
    pedido_id, imagem_id = r["pedido_id"], r["imagem_id"]
    campos = r.get("campos") or {}
    if not r.get("ok"):
        situacao = "FALHA"
    elif not r.get("completo"):
        situacao = "REVISAR"  # o OCR não achou todos os campos: vai para conferência manual
    else:
        situacao = lancar_nota(chave_da_nota(campos), pedido_id, imagem_id, campos)

    item = {"pedido_id": pedido_id, "imagem_id": imagem_id, "situacao": situacao,
            "campos": {k: v for k, v in campos.items() if v is not None},
            "instancia": r.get("instancia"), "zona": r.get("zona"),
            "tentativa": r.get("tentativa", 1), "inicio": r.get("inicio"),
            "fim": r.get("fim"), "registrado_em": agora_iso()}
    if situacao in ("LANCADA", "DUPLICADA"):
        item["chave_nota"] = chave_da_nota(campos)
    if r.get("erro"):
        item["erro"] = r["erro"]
    item = {k: v for k, v in item.items() if v is not None}

    # Transação: grava o item SÓ se ele ainda não existe E soma 1 no contador
    # do pedido. As duas coisas acontecem juntas ou nenhuma acontece, então um
    # resultado repetido não conta em dobro.
    transacao = [
        {"Put": {"TableName": TAB_ITENS,
                 "Item": {k: serializar(v) for k, v in item.items()},
                 "ConditionExpression": "attribute_not_exists(imagem_id)"}},
        {"Update": {"TableName": TAB_PEDIDOS,
                    "Key": {"pedido_id": {"S": pedido_id}},
                    "UpdateExpression": "ADD #p :um, #c :um",
                    "ExpressionAttributeNames": {"#p": "processadas",
                                                 "#c": CONTADOR[situacao]},
                    "ExpressionAttributeValues": {":um": {"N": "1"}}}},
    ]
    novo = True
    for tentativa in range(MAX_TENTATIVAS_TRANSACAO):
        try:
            ddb_cliente.transact_write_items(TransactItems=transacao)
            break
        except ClientError as e:
            codigos = [m.get("Code") for m in e.response.get("CancellationReasons", [])]
            if codigos and codigos[0] == "ConditionalCheckFailed":
                novo = False  # o item já existe: resultado repetido, não conta de novo
                log.info("resultado repetido descartado: %s/%s", pedido_id, imagem_id)
                break
            # As duas APIs somam no mesmo contador ao mesmo tempo: o DynamoDB
            # cancela uma das transações (TransactionConflict). Tentamos de
            # novo na hora, com espera crescente e aleatória.
            if "TransactionConflict" in codigos and tentativa < MAX_TENTATIVAS_TRANSACAO - 1:
                time.sleep(0.05 * 2 ** tentativa * (1 + random.random()))
                continue
            raise
    finalizar_se_completo(pedido_id)
    return novo


def finalizar_se_completo(pedido_id: str) -> None:
    try:
        pedidos.update_item(
            Key={"pedido_id": pedido_id},
            UpdateExpression="SET #st = :fim, concluido_em = :agora",
            ConditionExpression="#p >= #t AND #st <> :fim",
            ExpressionAttributeNames=NOMES_ATRIBUTOS,
            ExpressionAttributeValues={":fim": "CONCLUIDO", ":agora": agora_iso()})
        log.info("pedido %s concluído", pedido_id)
    except ClientError as e:
        if not condicao_falhou(e):
            raise


def consumir_resultados(parar: threading.Event) -> None:
    while not parar.is_set():
        try:
            resp = sqs_poll.receive_message(QueueUrl=FILA_RESULTADOS,
                                            MaxNumberOfMessages=10, WaitTimeSeconds=20)
        except Exception as e:
            log.warning("falha ao ler a fila de resultados: %s", e)
            time.sleep(2)
            continue
        for msg in resp.get("Messages", []):
            try:
                registrar_resultado(json.loads(msg["Body"]))
                sqs.delete_message(QueueUrl=FILA_RESULTADOS, ReceiptHandle=msg["ReceiptHandle"])
            except Exception:
                # não apaga: a mensagem volta para a fila e é tentada de novo
                log.exception("erro registrando resultado")


# ---------------------------------------------------------------- consultas


def consultar_itens(pedido_id: str) -> list[dict]:
    resultado, inicio = [], None
    while True:
        args = {"KeyConditionExpression": Key("pedido_id").eq(pedido_id), "ConsistentRead": True}
        if inicio:
            args["ExclusiveStartKey"] = inicio
        resp = itens.query(**args)
        resultado += resp["Items"]
        inicio = resp.get("LastEvaluatedKey")
        if not inicio:
            return resultado


def duracao_s(inicio: str | None, fim: str | None) -> float | None:
    if not (inicio and fim):
        return None
    return round((datetime.fromisoformat(fim) - datetime.fromisoformat(inicio)).total_seconds(), 1)


_cache_relatorio: dict[str, tuple[float, dict]] = {}


def relatorio_mensal(mes: str) -> dict:
    """Relatório que PODE vir desatualizado: lê o índice secundário global
    (consistência eventual) e guarda o resultado em memória por alguns segundos."""
    em_cache = _cache_relatorio.get(mes)
    if em_cache and time.time() - em_cache[0] < CACHE_RELATORIO_S:
        return em_cache[1]
    notas, inicio = [], None
    while True:
        args = {"IndexName": "por_mes", "KeyConditionExpression": Key("mes").eq(mes)}
        if inicio:
            args["ExclusiveStartKey"] = inicio
        resp = lancamentos.query(**args)
        notas += resp["Items"]
        inicio = resp.get("LastEvaluatedKey")
        if not inicio:
            break
    por_fornecedor = defaultdict(Decimal)
    for n in notas:
        por_fornecedor[n["fornecedor"]] += n["valor"]
    relatorio = {
        "mes": mes, "notas": len(notas),
        "total": str(sum(por_fornecedor.values(), Decimal(0))),
        "por_fornecedor": sorted(({"fornecedor": f, "total": str(v)}
                                  for f, v in por_fornecedor.items()),
                                 key=lambda x: Decimal(x["total"]), reverse=True),
        "gerado_em": agora_iso(), "pode_estar_desatualizado_ate_s": CACHE_RELATORIO_S + 1,
    }
    _cache_relatorio[mes] = (time.time(), relatorio)
    return relatorio


# --------------------------------------------------------------------- API


@asynccontextmanager
async def ciclo_de_vida(_app):
    parar = threading.Event()
    if CONSUMIR_RESULTADOS:
        threading.Thread(target=consumir_resultados, args=(parar,), daemon=True).start()
    yield
    parar.set()


app = FastAPI(title="Leitura de notas fiscais", lifespan=ciclo_de_vida)


@app.get("/saude")
def saude():
    return {"ok": True, "instancia": INSTANCIA, "zona": ZONA}


@app.post("/pedidos", status_code=202)
def post_pedido(response: Response, arquivo: UploadFile = File(...),
                idempotency_key: str | None = Header(default=None)):
    resposta = criar_pedido(arquivo.file.read(), idempotency_key, response)
    resposta["atendido_por"] = {"instancia": INSTANCIA, "zona": ZONA}
    return resposta


@app.get("/pedidos/{pedido_id}")
def get_pedido(pedido_id: str, itens: bool = False):
    # Situação do pedido: leitura forte (ConsistentRead), sempre a versão mais recente.
    p = pedidos.get_item(Key={"pedido_id": pedido_id}, ConsistentRead=True).get("Item")
    if not p:
        raise HTTPException(404, "pedido não encontrado")
    lista = consultar_itens(pedido_id)
    resposta = resumo_pedido(p)
    resposta["duracao_s"] = duracao_s(p.get("criado_em"), p.get("concluido_em"))
    resposta["por_instancia"] = dict(Counter(f"{i.get('instancia')} ({i.get('zona')})"
                                             for i in lista))
    resposta["reprocessadas"] = sum(1 for i in lista if int(i.get("tentativa", 1)) > 1)
    resposta["atendido_por"] = {"instancia": INSTANCIA, "zona": ZONA}
    if itens:
        resposta["itens"] = [{k: (str(v) if isinstance(v, Decimal) else v)
                              for k, v in i.items()} for i in lista]
    return resposta


@app.get("/relatorios/{mes}")
def get_relatorio(mes: str):
    if not re.fullmatch(r"\d{4}-\d{2}", mes):
        raise HTTPException(400, "use o formato AAAA-MM")
    return relatorio_mensal(mes)
