"""Leitura da ficha de ocorrência em PDF (documento de campo).

O agente de campo preenche a ficha (formulário PDF ou PDF gerado pelo celular) e a envia pela
interface ou deixa na pasta entrada/. Este módulo extrai o texto (e os campos do formulário,
quando o PDF tiver campos preenchíveis); quem entende o conteúdo é a IA (ia.interpretar).

Exceção tratada: PDF sem texto legível — típico de ficha fotografada ou digitalizada como imagem.
Nesse caso não há o que interpretar com segurança: o arquivo vai para erros/ com o motivo,
e o operador registra o pedido à mão (ou reenvia a ficha digitada).
"""
from __future__ import annotations

import re
from pathlib import Path

MINIMO_CARACTERES = 40   # menos que isso não dá para ser uma ficha preenchida


class ErroDocumento(ValueError):
    pass


def ler_pdf(caminho: Path) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        leitor = PdfReader(str(caminho))
    except (PdfReadError, OSError) as e:
        raise ErroDocumento(f"Arquivo não é um PDF válido: {e}") from e
    partes = []
    campos = leitor.get_fields() or {}
    preenchidos = {nome: c.get("/V") for nome, c in campos.items() if c.get("/V") not in (None, "")}
    if preenchidos:
        partes.append("\n".join(f"{nome}: {valor}" for nome, valor in preenchidos.items()))
    for pagina in leitor.pages:
        partes.append(pagina.extract_text() or "")
    texto = "\n".join(p.strip() for p in partes if p and p.strip())
    if len(texto.replace(" ", "")) < MINIMO_CARACTERES:
        raise ErroDocumento("PDF sem texto legível (provavelmente foto ou digitalização). "
                            "Envie a ficha digitada ou registre o pedido manualmente.")
    return texto


def limpar_formulario(texto: str) -> str:
    """Deixa só as opções marcadas do formulário.

    "[ ] acostamento" (não marcado) sai do texto; "Vítimas: [X] não" vira "Vítimas: não".
    Sem isso, a palavra "acostamento" de uma opção NÃO marcada levaria a uma leitura errada.
    """
    linhas = []
    for linha in texto.splitlines():
        linha = re.sub(r"\[\s\]\s*[^\[\n]*", "", linha)          # opções não marcadas
        linha = re.sub(r"\[\s*[xX]\s*\]\s*", "", linha)            # marca das opções escolhidas
        linha = " ".join(linha.split())
        if linha:
            linhas.append(linha)
    texto = "\n".join(linhas)
    # Rótulo seguido só de "não" (ex.: "Vítimas:\nnão") vira uma frase clara para a leitura.
    texto = re.sub(r"(?im)^(v[ií]timas)\s*:?\s*\n?\s*n[aã]o\b", "sem vítimas", texto)
    texto = re.sub(r"(?im)^(carga perigosa)\s*:?\s*\n?\s*n[aã]o\b", "sem carga perigosa", texto)
    return texto
