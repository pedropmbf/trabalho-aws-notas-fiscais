"""Extrai fornecedor, CNPJ, número, data e valor do texto lido pelo OCR.

O OCR erra caracteres (troca "/" por "|", "0" por "O" etc.), então as
expressões regulares aceitam pequenas variações. Tudo aqui é função pura,
sem acesso à rede: fácil de testar localmente.
"""
import re
from datetime import datetime

RE_CNPJ = re.compile(
    r"(\d{2})\s?[.,]?\s?(\d{3})\s?[.,]?\s?(\d{3})\s?[/|lI1]?\s?(\d{4})\s?[-–—~]?\s?(\d{2})"
)
RE_NUMERO = re.compile(r"NOTA\s*FISCAL\D{0,12}(\d{3,9})", re.IGNORECASE)
RE_NUMERO_ALT = re.compile(r"\bN\s?[º°o0\.]{1,2}\s*:?\s*(\d{3,9})", re.IGNORECASE)
RE_DATA_EMISSAO = re.compile(r"EMISS[AÃ]O\D{0,8}(\d{2})\s?/\s?(\d{2})\s?/\s?(\d{4})", re.IGNORECASE)
RE_DATA = re.compile(r"(\d{2})\s?/\s?(\d{2})\s?/\s?(\d{4})")
RE_VALOR = re.compile(r"(\d{1,3}(?:[.\s]\d{3})*,\d{2})")


# "CNPJ" como o OCR às vezes lê: "CNP)", "CNPI", "CNP.J"...
RE_ROTULO_CNPJ = re.compile(r"C\s?N\s?P\W?[J)I1l]?", re.IGNORECASE)


def _tem_cnpj(linha: str) -> bool:
    return bool(RE_ROTULO_CNPJ.search(linha))


def _linhas(texto: str) -> list[str]:
    return [l.strip() for l in texto.splitlines() if l.strip()]


def extrair_fornecedor(linhas: list[str]) -> str | None:
    """O nome do emitente é a linha logo antes da linha do CNPJ."""
    for i, linha in enumerate(linhas):
        if _tem_cnpj(linha) and i > 0:
            return linhas[i - 1].strip(" -:")
    # sem CNPJ legível: primeira linha com pelo menos 3 letras
    for linha in linhas:
        if len(re.findall(r"[A-Za-zÀ-ú]", linha)) >= 3:
            return linha.strip(" -:")
    return None


def extrair_cnpj(linhas: list[str]) -> str | None:
    for linha in linhas:
        if _tem_cnpj(linha):
            m = RE_CNPJ.search(linha)
            if m:
                return "".join(m.groups())
    return None


def extrair_numero(texto: str) -> str | None:
    m = RE_NUMERO.search(texto) or RE_NUMERO_ALT.search(texto)
    return str(int(m.group(1))) if m else None


def _data_valida(d: str, m: str, a: str) -> str | None:
    try:
        return datetime(int(a), int(m), int(d)).strftime("%d/%m/%Y")
    except ValueError:
        return None


def extrair_data(texto: str) -> str | None:
    m = RE_DATA_EMISSAO.search(texto)
    if m and (data := _data_valida(*m.groups())):
        return data
    for m in RE_DATA.finditer(texto):
        if data := _data_valida(*m.groups()):
            return data
    return None


def _para_decimal(valor_br: str) -> str:
    """'1.234,56' -> '1234.56' (texto, para não perder precisão)."""
    return valor_br.replace(" ", "").replace(".", "").replace(",", ".")


def extrair_valor(linhas: list[str]) -> str | None:
    # procura de baixo para cima: o total fica no fim da nota
    for linha in reversed(linhas):
        if "TOTAL" in linha.upper() and "ITE" not in linha.upper():
            valores = RE_VALOR.findall(linha)
            if valores:
                return _para_decimal(valores[-1])
    return None


def extrair_campos(texto: str) -> dict:
    linhas = _linhas(texto)
    return {
        "fornecedor": extrair_fornecedor(linhas),
        "cnpj": extrair_cnpj(linhas),
        "numero": extrair_numero(texto),
        "data": extrair_data(texto),
        "valor": extrair_valor(linhas),
    }


CAMPOS_OBRIGATORIOS = ("fornecedor", "cnpj", "numero", "data", "valor")


def campos_completos(campos: dict) -> bool:
    return all(campos.get(c) for c in CAMPOS_OBRIGATORIOS)
