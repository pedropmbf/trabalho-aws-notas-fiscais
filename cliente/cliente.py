"""Cliente de teste do sistema de leitura de notas fiscais.

Uso:
    python cliente/cliente.py enviar dados/notas.zip [--chave MINHA-CHAVE] [--acompanhar]
    python cliente/cliente.py status <pedido_id> [--acompanhar]
    python cliente/cliente.py relatorio 2026-11
    python cliente/cliente.py conferir <pedido_id> dados/gabarito.csv

O endereço da API vem de --api, da variável API_URL ou do arquivo .api_url
que o scripts/deploy.sh grava.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PRAZO = (3, 60)  # (conexão, leitura) em segundos


def sessao() -> requests.Session:
    """R3 no cliente: prazo de espera em toda chamada e até 4 novas tentativas
    com espera crescente (1 s, 2 s, 4 s, 8 s). O POST também é repetido,
    o que é seguro porque leva a chave de idempotência."""
    s = requests.Session()
    retry = Retry(total=4, backoff_factor=1, status_forcelist=[502, 503, 504],
                  allowed_methods=None, raise_on_status=False)
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    return s


def url_api(args) -> str:
    url = args.api or os.environ.get("API_URL")
    if not url and Path(".api_url").exists():
        url = Path(".api_url").read_text().strip()
    if not url:
        sys.exit("informe a API com --api, API_URL ou rode scripts/deploy.sh")
    return url.rstrip("/")


def hora() -> str:
    return datetime.now().strftime("%H:%M:%S")


def enviar(args):
    dados = Path(args.arquivo).read_bytes()
    chave = args.chave or hashlib.sha256(dados).hexdigest()
    print(f"[{hora()}] enviando {args.arquivo} ({len(dados) / 1e6:.1f} MB), Idempotency-Key={chave[:16]}...")
    r = sessao().post(f"{url_api(args)}/pedidos", headers={"Idempotency-Key": chave},
                      files={"arquivo": (Path(args.arquivo).name, dados, "application/zip")},
                      timeout=(3, 120))
    r.raise_for_status()
    resp = r.json()
    print(f"[{hora()}] HTTP {r.status_code}", json.dumps(resp, indent=2, ensure_ascii=False))
    if args.acompanhar:
        acompanhar(args, resp["pedido_id"])


def obter(args, pedido_id: str, itens=False) -> dict:
    r = sessao().get(f"{url_api(args)}/pedidos/{pedido_id}", params={"itens": itens}, timeout=PRAZO)
    r.raise_for_status()
    return r.json()


def acompanhar(args, pedido_id: str):
    while True:
        p = obter(args, pedido_id)
        print(f"[{hora()}] {p['status']:<11} {p['processadas']:>4}/{p['total']} "
              f"lançadas={p['lancadas']} duplicadas={p['duplicadas']} revisar={p['revisar']} "
              f"falhas={p['falhas']} reprocessadas={p['reprocessadas']} "
              f"por instância={p['por_instancia']}")
        if p["status"] == "CONCLUIDO":
            print(f"[{hora()}] concluído em {p.get('concluido_em')} (UTC); "
                  f"duração total {p.get('duracao_s')} s")
            return
        time.sleep(2)


def status(args):
    if args.acompanhar:
        acompanhar(args, args.pedido_id)
    else:
        print(json.dumps(obter(args, args.pedido_id, itens=args.itens), indent=2, ensure_ascii=False))


def relatorio(args):
    r = sessao().get(f"{url_api(args)}/relatorios/{args.mes}", timeout=PRAZO)
    r.raise_for_status()
    print(json.dumps(r.json(), indent=2, ensure_ascii=False))


def conferir(args):
    """Compara o que o OCR leu com o gabarito gerado."""
    p = obter(args, args.pedido_id, itens=True)
    lidos = {i["imagem_id"]: i for i in p["itens"]}
    with open(args.gabarito, encoding="utf-8") as f:
        gabarito = list(csv.DictReader(f))
    campos = ["fornecedor", "cnpj", "numero", "data", "valor"]
    acertos = {c: 0 for c in campos}
    for g in gabarito:
        lido = lidos.get(g["imagem_id"], {}).get("campos", {})
        for c in campos:
            if str(lido.get(c, "")).strip() == g[c]:
                acertos[c] += 1
    n = len(gabarito)
    esperadas = sum(1 for g in gabarito if g["duplicata_de"])
    print(f"imagens: {n}, resultados recebidos: {len(lidos)}")
    for c in campos:
        print(f"  {c:<10} {acertos[c]:>4}/{n}  ({100 * acertos[c] / n:.1f}%)")
    print(f"segundas fotos no gabarito: {esperadas}; marcadas DUPLICADA pelo sistema: {p['duplicadas']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api")
    sub = ap.add_subparsers(required=True)
    e = sub.add_parser("enviar")
    e.add_argument("arquivo")
    e.add_argument("--chave", help="chave de idempotência (padrão: hash do arquivo)")
    e.add_argument("--acompanhar", action="store_true")
    e.set_defaults(func=enviar)
    s = sub.add_parser("status")
    s.add_argument("pedido_id")
    s.add_argument("--acompanhar", action="store_true")
    s.add_argument("--itens", action="store_true")
    s.set_defaults(func=status)
    r = sub.add_parser("relatorio")
    r.add_argument("mes", help="AAAA-MM")
    r.set_defaults(func=relatorio)
    c = sub.add_parser("conferir")
    c.add_argument("pedido_id")
    c.add_argument("gabarito")
    c.set_defaults(func=conferir)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
