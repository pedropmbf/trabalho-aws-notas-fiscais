"""Serviço de trabalho: OCR das notas fiscais.

Cada instância roda PROCESSOS processos (por padrão, um por vCPU). Cada
processo retira UMA mensagem da fila de OCR por vez, ou seja, uma imagem
por processo, e roda o Tesseract nela.

Tolerância a falhas (R5):
- a mensagem só é apagada da fila DEPOIS que o resultado foi publicado;
- enquanto a imagem é processada, uma thread de "batimento" estende o prazo
  de invisibilidade da mensagem. Se a instância morre, o batimento para e a
  mensagem reaparece na fila em até VISIBILIDADE_S segundos, e a outra
  instância a processa;
- se a instância morrer depois de publicar o resultado e antes de apagar a
  mensagem, o resultado sai duas vezes: o serviço de entrada descarta o
  repetido (idempotência por pedido_id + imagem_id).

Dados que este serviço possui: o bucket com o texto bruto lido pelo OCR.
"""
import io
import json
import logging
import multiprocessing as mp
import os
import signal
import threading
import time
from datetime import datetime, timezone

import boto3
import pytesseract
from botocore.config import Config
from PIL import Image

from extrator import campos_completos, extrair_campos

REGIAO = os.environ.get("AWS_REGION", "us-east-1")
FILA_OCR = os.environ["FILA_OCR_URL"]
FILA_RESULTADOS = os.environ["FILA_RESULTADOS_URL"]
BUCKET_TEXTOS = os.environ["BUCKET_TEXTOS"]
INSTANCIA = os.environ.get("INSTANCE_ID", "local")
ZONA = os.environ.get("AZ", "local")
PROCESSOS = int(os.environ.get("PROCESSOS") or os.cpu_count() or 2)
VISIBILIDADE_S = int(os.environ.get("VISIBILIDADE_S", "30"))
# Depois de MAX_TENTATIVAS recebimentos com erro, publicamos um resultado de
# falha em vez de devolver a mensagem (a DLQ, com 5 recebimentos, é a rede de
# segurança para o caso de nem isso funcionar).
MAX_TENTATIVAS = int(os.environ.get("MAX_TENTATIVAS", "4"))
PRAZO_OCR_S = int(os.environ.get("PRAZO_OCR_S", "60"))

# R3: prazo de espera e novas tentativas com espera crescente em toda chamada
# à AWS. O modo "standard" do botocore faz backoff exponencial com jitter.
CFG = Config(region_name=REGIAO, connect_timeout=2, read_timeout=10,
             retries={"max_attempts": 4, "mode": "standard"})
# A leitura da fila usa long polling de 20 s: o prazo de leitura precisa ser maior.
CFG_POLL = Config(region_name=REGIAO, connect_timeout=2, read_timeout=30,
                  retries={"max_attempts": 4, "mode": "standard"})

# Uma só thread do Tesseract por processo: o paralelismo vem dos processos.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

log = logging.getLogger("ocr-worker")


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Batimento(threading.Thread):
    """Estende a invisibilidade da mensagem enquanto ela é processada."""

    def __init__(self, sqs, recibo: str):
        super().__init__(daemon=True)
        self.sqs, self.recibo = sqs, recibo
        self.parar = threading.Event()

    def run(self):
        while not self.parar.wait(VISIBILIDADE_S / 3):
            try:
                self.sqs.change_message_visibility(
                    QueueUrl=FILA_OCR, ReceiptHandle=self.recibo,
                    VisibilityTimeout=VISIBILIDADE_S)
            except Exception as e:  # o processamento segue; no pior caso a mensagem é refeita
                log.warning("batimento falhou: %s", e)


def ler_nota(s3, bucket: str, chave: str) -> str:
    dados = s3.get_object(Bucket=bucket, Key=chave)["Body"].read()
    imagem = Image.open(io.BytesIO(dados))
    return pytesseract.image_to_string(imagem, lang="por", timeout=PRAZO_OCR_S)


def processar(sqs, s3, msg: dict) -> None:
    pedido = json.loads(msg["Body"])
    tentativa = int(msg["Attributes"]["ApproximateReceiveCount"])
    recibo = msg["ReceiptHandle"]
    batimento = Batimento(sqs, recibo)
    batimento.start()
    inicio = agora_iso()
    resultado = {
        "pedido_id": pedido["pedido_id"],
        "imagem_id": pedido["imagem_id"],
        "instancia": INSTANCIA,
        "zona": ZONA,
        "pid": os.getpid(),
        "tentativa": tentativa,
        "inicio": inicio,
    }
    try:
        texto = ler_nota(s3, pedido["bucket"], pedido["chave"])
        campos = extrair_campos(texto)
        chave_texto = f"{pedido['pedido_id']}/{pedido['imagem_id']}.txt"
        # mesma chave em toda tentativa: repetir só sobrescreve (idempotente)
        s3.put_object(Bucket=BUCKET_TEXTOS, Key=chave_texto,
                      Body=texto.encode("utf-8"), ContentType="text/plain; charset=utf-8")
        resultado.update(ok=True, campos=campos, completo=campos_completos(campos),
                         texto_s3=f"s3://{BUCKET_TEXTOS}/{chave_texto}")
    except Exception as e:
        if tentativa < MAX_TENTATIVAS:
            raise  # não apaga: a mensagem volta para a fila e será tentada de novo
        resultado.update(ok=False, erro=f"{type(e).__name__}: {e}")
    finally:
        batimento.parar.set()

    resultado["fim"] = agora_iso()
    sqs.send_message(QueueUrl=FILA_RESULTADOS, MessageBody=json.dumps(resultado))
    sqs.delete_message(QueueUrl=FILA_OCR, ReceiptHandle=recibo)
    log.info("pedido=%s imagem=%s tentativa=%d ok=%s",
             pedido["pedido_id"], pedido["imagem_id"], tentativa, resultado["ok"])


def laco_do_processo(numero: int) -> None:
    """Corpo de cada processo: retira uma mensagem por vez e processa."""
    logging.basicConfig(level=logging.INFO,
                        format=f"%(asctime)s [p{numero}] %(levelname)s %(message)s")
    sqs = boto3.client("sqs", config=CFG)
    sqs_poll = boto3.client("sqs", config=CFG_POLL)
    s3 = boto3.client("s3", config=CFG)
    while True:
        try:
            resp = sqs_poll.receive_message(
                QueueUrl=FILA_OCR, MaxNumberOfMessages=1, WaitTimeSeconds=20,
                VisibilityTimeout=VISIBILIDADE_S,
                AttributeNames=["ApproximateReceiveCount"])
        except Exception as e:
            log.warning("falha ao ler a fila: %s", e)
            time.sleep(2)
            continue
        for msg in resp.get("Messages", []):
            try:
                processar(sqs, s3, msg)
            except Exception:
                log.exception("erro processando mensagem; ela voltará para a fila")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [main] %(message)s")
    log.info("instância %s (%s) iniciando %d processos", INSTANCIA, ZONA, PROCESSOS)
    processos: dict[int, mp.Process] = {}

    def iniciar(n: int):
        p = mp.Process(target=laco_do_processo, args=(n,), daemon=True)
        p.start()
        processos[n] = p

    for n in range(PROCESSOS):
        iniciar(n)

    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    # supervisor: se um processo morrer, sobe outro no lugar
    while True:
        time.sleep(5)
        for n, p in list(processos.items()):
            if not p.is_alive():
                log.warning("processo %d morreu (código %s); reiniciando", n, p.exitcode)
                iniciar(n)


if __name__ == "__main__":
    main()
