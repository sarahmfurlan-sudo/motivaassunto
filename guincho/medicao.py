"""Mede o tempo da parte automática do fluxo com os exemplos do repositório.

Roda num banco temporário (não mexe no banco real) e cronometra, para cada exemplo, o tempo
entre a chegada do pedido e a proposta pronta para aprovação (interpretação + regra + registro).
O resultado alimenta a estimativa de ganho (docs/ganho.md).
"""
from __future__ import annotations

import shutil
import statistics
import tempfile
import time
from pathlib import Path

from . import config


def medir() -> dict:
    exemplos = config.RAIZ / "exemplos"
    banco_real = config.BANCO
    pasta = Path(tempfile.mkdtemp())
    config.BANCO = pasta / "medicao.db"
    try:
        from . import captura_arquivo, pipeline
        tempos = []
        textos = captura_arquivo.ler_planilha(exemplos / "ocorrencias_turno.csv")
        coluna = captura_arquivo.coluna_texto(textos)
        for texto in textos[coluna]:
            inicio = time.perf_counter()
            pipeline.processar(texto, "medicao", "medicao")
            tempos.append(time.perf_counter() - inicio)
        for pdf in sorted(exemplos.glob("ficha_ocorrencia_0[12].pdf")):
            copia = pasta / pdf.name
            shutil.copy(pdf, copia)
            inicio = time.perf_counter()
            pipeline.processar_documento(copia, "medicao", "medicao")
            tempos.append(time.perf_counter() - inicio)
    finally:
        config.BANCO = banco_real
        shutil.rmtree(pasta, ignore_errors=True)
    metodo = f"IA local {config.MODELO_IA}" if config.USAR_IA else "plano B por regras"
    resumo = {"pedidos": len(tempos), "metodo": metodo,
              "media_s": round(statistics.mean(tempos), 2), "maximo_s": round(max(tempos), 2)}
    print(f"{resumo['pedidos']} pedidos | interpretação: {metodo} | "
          f"média {resumo['media_s']} s | máximo {resumo['maximo_s']} s por pedido até a proposta de aprovação")
    return resumo
