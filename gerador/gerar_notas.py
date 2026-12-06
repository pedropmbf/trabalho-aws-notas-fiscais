"""Gera imagens de notas fiscais FICTÍCIAS para a demonstração.

Uso:
    python gerador/gerar_notas.py --quantidade 300 --saida dados

Cria:
    dados/notas/nota_0001.jpg ...   as imagens
    dados/notas.zip                 o pacote enviado ao sistema
    dados/gabarito.csv              os valores certos, para medir o acerto do OCR

Cerca de 5% das imagens são uma SEGUNDA FOTO de uma nota já gerada (mesmo
CNPJ e número, ruído e inclinação diferentes): servem para mostrar que cada
nota é lançada uma única vez. Os fornecedores, CNPJs e valores são inventados.
"""
import argparse
import csv
import random
import zipfile
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FORNECEDORES = [
    "MERCADINHO BOA VISTA LTDA", "PANIFICADORA SAO BRAZ LTDA", "FARMACIA NAZARE LTDA",
    "AUTO POSTO MARCO LTDA", "PAPELARIA UMARIZAL LTDA", "AÇAI DO PORTO LTDA",
    "SUPERMERCADO GUAMA LTDA", "ELETRO PEDREIRA LTDA", "RESTAURANTE VER O RIO LTDA",
    "LIVRARIA BATISTA CAMPOS LTDA", "CASA DAS TINTAS ICOARACI LTDA", "OTICA REDUTO LTDA",
    "HORTIFRUTI JURUNAS LTDA", "INFORMATICA CREMACAO LTDA", "MATERIAIS SACRAMENTA LTDA",
]
RUAS = ["AV. ALMIRANTE BARROSO", "TV. QUINTINO BOCAIUVA", "AV. NAZARE", "RUA DOS MUNDURUCUS",
        "AV. GOV. JOSE MALCHER", "TV. 14 DE MARCO", "RUA DOS PARIQUIS"]
PRODUTOS = [("ARROZ 5KG", 24.90), ("FEIJAO 1KG", 8.49), ("CAFE 500G", 17.90),
            ("PAPEL A4 500FL", 32.50), ("CANETA AZUL", 2.30), ("DIPIRONA 500MG", 9.80),
            ("GASOLINA COMUM L", 6.19), ("PAO FRANCES KG", 15.99), ("ACAI 1L", 28.00),
            ("TINTA ACRILICA 3,6L", 89.90), ("CABO HDMI 2M", 39.90), ("REFRIGERANTE 2L", 10.50),
            ("DETERGENTE 500ML", 2.99), ("LEITE 1L", 5.79), ("CADERNO 10 MAT", 27.90)]
# Fontes com zero SEM traço/ponto: o zero cortado (Consolas) é lido como 8 ou 9 pelo Tesseract.
FONTES = ["lucon.ttf", "C:/Windows/Fonts/lucon.ttf", "courbd.ttf", "C:/Windows/Fonts/courbd.ttf",
          "LiberationMono-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
          "DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]


def fonte(tamanho: int):
    for nome in FONTES:
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def cnpj_valido(rng: random.Random) -> str:
    """CNPJ inventado, mas com dígitos verificadores corretos."""
    base = [rng.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        resto = sum(d * p for d, p in zip(base, pesos)) % 11
        base.append(0 if resto < 2 else 11 - resto)
    d = "".join(map(str, base))
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def moeda(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def nova_nota(rng: random.Random, cnpjs: dict) -> dict:
    fornecedor = rng.choice(FORNECEDORES)
    cnpj = cnpjs.setdefault(fornecedor, cnpj_valido(rng))
    itens = []
    for _ in range(rng.randint(2, 7)):
        produto, preco = rng.choice(PRODUTOS)
        qtd = rng.randint(1, 5)
        preco = round(preco * rng.uniform(0.9, 1.1), 2)
        itens.append((produto, qtd, preco, round(qtd * preco, 2)))
    emissao = date(2026, 9, 1) + timedelta(days=rng.randint(0, 90))
    return {
        "fornecedor": fornecedor, "cnpj": cnpj, "numero": rng.randint(1000, 999999),
        "serie": rng.randint(1, 9), "data": emissao.strftime("%d/%m/%Y"),
        "hora": f"{rng.randint(8, 21):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}",
        "endereco": f"{rng.choice(RUAS)}, {rng.randint(10, 3000)} - BELEM/PA",
        "itens": itens, "total": round(sum(i[3] for i in itens), 2),
    }


def desenhar(nota: dict, rng: random.Random) -> Image.Image:
    largura, altura = 900, 140 + 38 * (14 + len(nota["itens"]))
    fundo = rng.randint(232, 250)
    img = Image.new("L", (largura, altura), fundo)
    d = ImageDraw.Draw(img)
    f_titulo, f_texto = fonte(30), fonte(24)
    y = 40

    def linha(texto, f=f_texto, x=40, passo=36):
        nonlocal y
        d.text((x, y), texto, fill=rng.randint(0, 40), font=f)
        y += passo

    linha(nota["fornecedor"], f_titulo, passo=44)
    linha(f"CNPJ: {nota['cnpj']}")
    linha(nota["endereco"])
    linha("-" * 56)
    linha("DOCUMENTO AUXILIAR DA NOTA FISCAL DE CONSUMIDOR")
    linha(f"NOTA FISCAL N {nota['numero']:09d}  SERIE {nota['serie']:03d}")
    linha(f"EMISSAO: {nota['data']} {nota['hora']}")
    linha("-" * 56)
    linha("DESCRICAO            QTD   VL.UNIT    VL.ITEM")
    for produto, qtd, preco, subtotal in nota["itens"]:
        linha(f"{produto:<20} {qtd:>3} {moeda(preco):>9} {moeda(subtotal):>10}")
    linha("-" * 56)
    linha(f"QTD. TOTAL DE ITENS {len(nota['itens'])}")
    linha(f"VALOR TOTAL R$ {moeda(nota['total'])}", f_titulo, passo=48)
    linha(f"FORMA DE PAGAMENTO: {rng.choice(['DINHEIRO', 'PIX', 'CARTAO DEBITO', 'CARTAO CREDITO'])}")
    linha("CONSULTE PELA CHAVE DE ACESSO EM WWW.SEFA.PA.GOV.BR")

    # "foto": manchas, leve inclinação e desfoque
    for _ in range(rng.randint(200, 600)):
        x, yy = rng.randint(0, largura - 1), rng.randint(0, altura - 1)
        d.point((x, yy), fill=rng.randint(120, 200))
    img = img.rotate(rng.uniform(-1.2, 1.2), expand=True, fillcolor=fundo)
    return img.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.7)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quantidade", type=int, default=300)
    ap.add_argument("--saida", default="dados")
    ap.add_argument("--repetidas", type=float, default=0.05, help="fração de segundas fotos")
    ap.add_argument("--semente", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.semente)
    pasta = Path(args.saida) / "notas"
    pasta.mkdir(parents=True, exist_ok=True)
    cnpjs: dict = {}
    notas: list[dict] = []
    linhas_gabarito = []

    for i in range(1, args.quantidade + 1):
        duplicata_de = ""
        if notas and rng.random() < args.repetidas:
            original = rng.choice(notas)
            nota, duplicata_de = original["nota"], original["arquivo"]
        else:
            nota = nova_nota(rng, cnpjs)
        arquivo = f"nota_{i:04d}.jpg"
        desenhar(nota, rng).save(pasta / arquivo, "JPEG", quality=rng.randint(70, 90))
        if not duplicata_de:
            notas.append({"nota": nota, "arquivo": arquivo})
        linhas_gabarito.append({
            "imagem_id": arquivo[:-4], "fornecedor": nota["fornecedor"],
            "cnpj": nota["cnpj"].replace(".", "").replace("/", "").replace("-", ""),
            "numero": str(nota["numero"]), "data": nota["data"],
            "valor": f"{nota['total']:.2f}", "duplicata_de": duplicata_de,
        })
        if i % 50 == 0:
            print(f"{i} imagens geradas")

    with open(Path(args.saida) / "gabarito.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas_gabarito[0]))
        w.writeheader()
        w.writerows(linhas_gabarito)

    zip_path = Path(args.saida) / "notas.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:
        for img in sorted(pasta.glob("*.jpg")):
            z.write(img, img.name)
    repetidas = sum(1 for l in linhas_gabarito if l["duplicata_de"])
    print(f"pronto: {args.quantidade} imagens ({repetidas} segundas fotos) em {zip_path}")


if __name__ == "__main__":
    main()
