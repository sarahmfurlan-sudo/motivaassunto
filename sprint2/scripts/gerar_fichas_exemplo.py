"""Gera as fichas de ocorrência de exemplo (exemplos/ficha_ocorrencia_*.pdf).

Uso: python scripts/gerar_fichas_exemplo.py   (precisa de: pip install reportlab)
O modelo segue os campos do Boletim de Inspeção do DNER (IPR-699): local, tipo de ocorrência,
descrição e providências. Os dados são fictícios.
"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

PASTA = Path(__file__).resolve().parent.parent / "exemplos"

FICHAS = {
    "ficha_ocorrencia_01.pdf": {
        "Data/hora": "28/11/2026 07:42", "Agente": "Insp. Marina Souza (mat. 4471)",
        "Rodovia": "SP-348 (Bandeirantes)", "Km": "98", "Sentido": "interior",
        "Posição na via": "[X] faixa de rolamento  [ ] acostamento  [ ] canteiro",
        "Veículo": "carreta (caminhão com semirreboque)", "Placa": "FKR3C21",
        "Tipo de ocorrência": "[ ] acidente  [X] pane mecânica  [ ] pneu  [ ] outro",
        "Vítimas": "[ ] sim  [X] não", "Carga perigosa": "[ ] sim  [X] não",
        "Descrição": "Carreta parada na faixa da direita com pane no motor, ocupando a faixa. "
                     "Motorista fora do veículo, sem ferimentos. Necessário guincho pesado.",
        "Providências": "Sinalização com cones montada 100 m antes do veículo.",
    },
    "ficha_ocorrencia_02.pdf": {
        "Data/hora": "28/11/2026 08:15", "Agente": "Insp. Carlos Lima (mat. 3902)",
        "Rodovia": "Raposo Tavares", "Km": "", "Sentido": "capital",
        "Posição na via": "[ ] faixa de rolamento  [X] acostamento  [ ] canteiro",
        "Veículo": "carro de passeio", "Placa": "",
        "Tipo de ocorrência": "[ ] acidente  [ ] pane mecânica  [X] pneu  [ ] outro",
        "Vítimas": "[ ] sim  [X] não", "Carga perigosa": "[ ] sim  [X] não",
        "Descrição": "Carro com dois pneus estourados no acostamento, perto do posto de pesagem. "
                     "Condutora aguardando no local.",
        "Providências": "Orientada a permanecer atrás da defensa.",
    },
}


def desenhar(c, campos):
    largura, altura = A4
    y = altura - 2 * cm
    c.setFont("Helvetica-Bold", 15)
    c.drawString(2 * cm, y, "FICHA DE OCORRÊNCIA — INSPEÇÃO DE TRÁFEGO")
    y -= 0.6 * cm
    c.setFont("Helvetica", 9)
    c.drawString(2 * cm, y, "Concessionária (exemplo fictício) · preencher em campo e enviar ao CCO")
    y -= 1 * cm
    for rotulo, valor in campos.items():
        c.setFont("Helvetica-Bold", 10)
        c.drawString(2 * cm, y, f"{rotulo}:")
        c.setFont("Helvetica", 10)
        palavras, linha, linhas = (valor or "").split(), "", []
        for p in palavras:
            if c.stringWidth(f"{linha} {p}", "Helvetica", 10) > largura - 8.5 * cm:
                linhas.append(linha)
                linha = p
            else:
                linha = f"{linha} {p}".strip()
        linhas.append(linha)
        for i, l in enumerate(linhas):
            c.drawString(6 * cm, y - i * 0.5 * cm, l)
        y -= 0.5 * cm * max(1, len(linhas)) + 0.35 * cm
    c.line(2 * cm, 3 * cm, 9 * cm, 3 * cm)
    c.drawString(2 * cm, 2.5 * cm, "Assinatura do agente")


def main():
    for nome, campos in FICHAS.items():
        c = canvas.Canvas(str(PASTA / nome), pagesize=A4)
        desenhar(c, campos)
        c.save()
    # Ficha "digitalizada": só imagem, sem texto (exceção tratada pela automação).
    from reportlab.lib.utils import ImageReader
    from PIL import Image, ImageDraw
    img = Image.new("L", (1240, 1754), 255)
    d = ImageDraw.Draw(img)
    d.text((120, 120), "FICHA DE OCORRENCIA (digitalizada)", fill=0)
    for i in range(14):
        d.line((120, 260 + i * 80, 1120, 260 + i * 80), fill=120, width=2)
    c = canvas.Canvas(str(PASTA / "ficha_ocorrencia_03_digitalizada.pdf"), pagesize=A4)
    c.drawImage(ImageReader(img), 0, 0, *A4)
    c.save()


if __name__ == "__main__":
    main()
