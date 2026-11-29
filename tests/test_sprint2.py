"""Sprint 2: aprovação humana, ficha em PDF, exceções e relatório de encerramento."""
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

EXEMPLOS = Path(__file__).resolve().parent.parent / "exemplos"
RELATO = "Carreta com pane na faixa da direita, SP-348 km 98 sentido interior"


def test_nada_e_encaminhado_sem_aprovacao(ambiente_isolado):
    from guincho import config, pipeline, registro
    r = pipeline.processar(RELATO, "interface", "Insp. Marina")
    assert r["status"] == "aguardando_aprovacao"
    assert not list(config.PASTA_SAIDA_EMAILS.glob("*.eml"))
    r = pipeline.aprovar(r["protocolo"], "Sup. Ana")
    assert r["status"] == "encaminhada" and len(list(config.PASTA_SAIDA_EMAILS.glob("*.eml"))) == 1
    eventos = [e["evento"] for e in registro.obter(r["protocolo"])["eventos"]]
    assert eventos[-2:] == ["aprovada", "encaminhada"]


def test_aprovar_exige_nome_e_nao_aprova_duas_vezes():
    from guincho import pipeline
    r = pipeline.processar(RELATO, "interface", "x")
    with pytest.raises(pipeline.ErroAprovacao):
        pipeline.aprovar(r["protocolo"], "")
    pipeline.aprovar(r["protocolo"], "Sup. Ana")
    with pytest.raises(pipeline.ErroAprovacao):
        pipeline.aprovar(r["protocolo"], "Sup. Ana")


def test_correcao_do_aprovador_recalcula_o_destino():
    from guincho import pipeline, registro
    r = pipeline.processar("Carro com pneu furado no acostamento da Raposo Tavares sentido capital", "interface", "x")
    assert r["base"] == "CCO"                                   # sem km => Mesa de Triagem
    r = pipeline.aprovar(r["protocolo"], "Sup. Ana", {"km": "35"})
    assert r["base"] == "Base Operacional Cotia" and r["status"] == "encaminhada"
    aprov = next(e for e in registro.obter(r["protocolo"])["eventos"] if e["evento"] == "aprovada")
    assert json.loads(aprov["detalhe"])["correcoes"] == {"km": "35"}


def test_rejeicao_exige_motivo():
    from guincho import pipeline
    r = pipeline.processar(RELATO, "interface", "x")
    with pytest.raises(pipeline.ErroAprovacao):
        pipeline.rejeitar(r["protocolo"], "Sup. Ana", "")
    r = pipeline.rejeitar(r["protocolo"], "Sup. Ana", "Pedido duplicado: já atendido pelo protocolo anterior")
    assert r["status"] == "rejeitada"


def test_ficha_pdf_e_lida_e_vira_solicitacao(ambiente_isolado):
    from guincho import pipeline, registro
    copia = ambiente_isolado / "ficha.pdf"
    shutil.copy(EXEMPLOS / "ficha_ocorrencia_01.pdf", copia)
    r = pipeline.processar_documento(copia, "pdf", "x")
    assert (r["rodovia"], r["km"], r["tipo_veiculo"], r["prioridade"]) == ("SP-348", 98, "caminhao", "alta")
    reg = registro.obter(r["protocolo"])
    assert reg["placa"] == "FKR3C21" and reg["posicao"] == "faixa_de_rolamento" and not reg["vitimas"]
    assert reg["documento_origem"] == "ficha.pdf"
    assert pipeline.processar_documento(copia, "pdf", "x")["duplicado"]   # mesma ficha não duplica


def test_ficha_sem_km_vai_para_triagem_na_aprovacao(ambiente_isolado):
    from guincho import pipeline
    copia = ambiente_isolado / "ficha2.pdf"
    shutil.copy(EXEMPLOS / "ficha_ocorrencia_02.pdf", copia)
    r = pipeline.processar_documento(copia, "pdf", "x")
    assert r["rodovia"] == "SP-270" and r["km"] is None and r["responsavel"] == "Mesa de Triagem do CCO"


def test_ficha_digitalizada_e_excecao_e_vai_para_erros(ambiente_isolado):
    from guincho import captura_arquivo, config, documento, registro
    with pytest.raises(documento.ErroDocumento):
        documento.ler_pdf(EXEMPLOS / "ficha_ocorrencia_03_digitalizada.pdf")
    shutil.copy(EXEMPLOS / "ficha_ocorrencia_03_digitalizada.pdf", config.PASTA_ENTRADA / "f3.pdf")
    shutil.copy(EXEMPLOS / "ficha_ocorrencia_01.pdf", config.PASTA_ENTRADA / "f1.pdf")
    resultados = captura_arquivo.recolher()
    assert len(resultados) == 1 and len(registro.listar()) == 1
    assert [p.name.endswith("f3.pdf") for p in config.PASTA_ERROS.iterdir()] == [True]


def test_aprovacao_atrasada_gera_um_alerta(ambiente_isolado):
    from guincho import config, pipeline, registro
    r = pipeline.processar(RELATO, "interface", "x")                 # prioridade alta: prazo 5 min
    assert pipeline.verificar_aprovacoes_atrasadas() == []
    depois = datetime.now() + timedelta(minutes=6)
    assert pipeline.verificar_aprovacoes_atrasadas(depois) == [r["protocolo"]]
    assert pipeline.verificar_aprovacoes_atrasadas(depois) == []      # alerta só uma vez
    assert (config.PASTA_SAIDA_EMAILS / f"{r['protocolo']}-alerta.eml").exists()
    assert "alerta_aprovacao_atrasada" in [e["evento"] for e in registro.obter(r["protocolo"])["eventos"]]


def test_relatorio_de_encerramento_precisa_de_aprovacao(ambiente_isolado):
    from guincho import config, pipeline
    r = pipeline.aprovar(pipeline.processar(RELATO, "interface", "x")["protocolo"], "Sup. Ana")
    with pytest.raises(pipeline.ErroAprovacao):
        pipeline.concluir_missao(r["protocolo"], "")                  # precisa dizer o que foi feito
    c = pipeline.concluir_missao(r["protocolo"], "Guincho pesado removeu a carreta às 08:55.", "Base")
    assert c["status"] == "concluida" and c["relatorio_status"] == "aguardando_aprovacao"
    assert c["relatorio_metodo"] == "modelo_fixo" and r["protocolo"] in c["relatorio"]
    assert not list(config.PASTA_RELATORIOS.glob("*.md"))           # nada arquivado sem aprovação
    final = pipeline.aprovar_relatorio(r["protocolo"], "Sup. Ana", c["relatorio"] + "\nRevisado.")
    assert final["status"] == "arquivada" and Path(final["relatorio_arquivo"]).exists()


def test_relatorio_usa_ia_e_descarta_texto_incompleto(monkeypatch):
    from guincho import config, ollama, pipeline
    monkeypatch.setattr(config, "USAR_IA", True)
    respostas = iter([
        {"role": "assistant", "content": "Texto sem as seções pedidas."},
    ])
    monkeypatch.setattr(ollama, "chat", lambda *a, **k: next(respostas))
    monkeypatch.setattr(config, "USAR_IA", False)
    r = pipeline.aprovar(pipeline.processar(RELATO, "interface", "x")["protocolo"], "Sup. Ana")
    monkeypatch.setattr(config, "USAR_IA", True)
    c = pipeline.concluir_missao(r["protocolo"], "Removida às 08:55.")
    assert c["relatorio_metodo"] == "modelo_fixo"                   # IA incompleta => modelo fixo

    def boa(mensagens, **k):
        dados = json.loads(mensagens[1]["content"].split("\n", 1)[1])
        assert "observacoes_encerramento" in dados and dados["protocolo"]   # IA recebe só o registro
        corpo = "\n".join(f"## {s}\ntexto" for s in ("Ocorrência", "Atendimento", "Linha do tempo", "Observações"))
        return {"role": "assistant", "content": f"# Relatório de encerramento — {dados['protocolo']}\n{corpo}"}

    monkeypatch.setattr(config, "USAR_IA", False)
    r2 = pipeline.aprovar(pipeline.processar(RELATO + " (2)", "interface", "x")["protocolo"], "Sup. Ana")
    monkeypatch.setattr(config, "USAR_IA", True)
    monkeypatch.setattr(ollama, "chat", boa)
    c2 = pipeline.concluir_missao(r2["protocolo"], "Removida às 09:10.")
    assert c2["relatorio_metodo"] == f"ia:{config.MODELO_IA}"


def test_agente_de_voz_conclui_missao_com_confirmacao():
    from guincho import agente_voz, pipeline
    r = pipeline.aprovar(pipeline.processar(RELATO, "voz", "x")["protocolo"], "Sup. Ana")
    sem = agente_voz.executar_ferramenta("concluir_missao", {"protocolo": r["protocolo"],
                                         "observacoes": "removida", "confirmado_pelo_usuario": False})
    assert sem["erro"] == "confirmacao_pendente"
    ok = agente_voz.executar_ferramenta("concluir_missao", {"protocolo": r["protocolo"],
                                        "observacoes": "Carreta removida às 08:55", "confirmado_pelo_usuario": True})
    assert ok["ok"] and ok["relatorio_status"] == "aguardando_aprovacao"
    de_novo = agente_voz.executar_ferramenta("concluir_missao", {"protocolo": r["protocolo"],
                                             "observacoes": "x", "confirmado_pelo_usuario": True})
    assert not de_novo["ok"] and "Só é possível concluir" in de_novo["mensagem_para_falar"]


def test_banco_da_sprint1_ganha_colunas_novas(ambiente_isolado):
    import sqlite3
    from guincho import config, registro
    con = sqlite3.connect(config.BANCO)
    con.execute("CREATE TABLE solicitacoes (protocolo TEXT PRIMARY KEY, criado_em TEXT NOT NULL, "
                "canal TEXT NOT NULL, origem_id TEXT UNIQUE, texto_original TEXT NOT NULL, status TEXT NOT NULL)")
    con.commit(); con.close()
    with registro.conexao() as c:
        colunas = {r[1] for r in c.execute("PRAGMA table_info(solicitacoes)")}
    assert {"aprovado_por", "relatorio", "documento_origem"} <= colunas
