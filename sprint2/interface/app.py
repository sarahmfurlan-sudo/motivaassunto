"""Interface web do fluxo de guincho (Streamlit).

Abrir:  python -m guincho interface      (ou: streamlit run interface/app.py)

Abas: Nova solicitação (texto ou ficha em PDF) · Aprovações · Em atendimento · Relatórios · Histórico.
A interface só chama as funções do pipeline: o caminho é o mesmo do e-mail, da planilha e da voz.
"""
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from guincho import config, ia, pipeline, registro  # noqa: E402
from guincho.documento import ErroDocumento  # noqa: E402

st.set_page_config(page_title="Guincho · Motiva", page_icon="🚛", layout="wide")

ROTULO = {"alta": "🔴 ALTA", "media": "🟠 MÉDIA", "baixa": "🟢 BAIXA"}


def local(r):
    km = f"km {r['km']:g}" if r.get("km") is not None else "km ?"
    return f"{r.get('rodovia') or 'rodovia ?'} {km} · sentido {r.get('sentido') or '?'}"


def mostrar_resultado(r):
    st.success(f"Protocolo **{r['protocolo']}** registrado · {ROTULO[r['prioridade']]} · "
               f"{local(r)}. Aguardando aprovação na aba **Aprovações**.")


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("🚛 Guincho · Motiva")
    st.caption(f"Interpretação: {'IA local ' + config.MODELO_IA if config.USAR_IA else 'plano B por regras'}")
    aprovador = st.text_input("Seu nome (supervisor)", value=st.session_state.get("aprovador", ""))
    st.session_state["aprovador"] = aprovador
    if st.button("Verificar e-mail, pasta e prazos agora"):
        from guincho.__main__ import uma_rodada
        with st.spinner("Verificando..."):
            novos = uma_rodada()
        st.info(f"{len(novos)} solicitação(ões) processada(s).")
    pend = len(registro.listar_por_status("aguardando_aprovacao"))
    rel = len(registro.relatorios_pendentes())
    st.metric("Aguardando aprovação", pend)
    st.metric("Relatórios para revisar", rel)

aba_nova, aba_aprov, aba_atend, aba_rel, aba_hist = st.tabs(
    ["Nova solicitação", "Aprovações", "Em atendimento", "Relatórios", "Histórico"])

# ---------------------------------------------------------------- nova solicitação
with aba_nova:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Relato")
        with st.form("relato"):
            solicitante = st.text_input("Solicitante", placeholder="Insp. Marina")
            texto = st.text_area("Relato do agente de campo",
                                 placeholder="Carreta quebrada na faixa da direita, SP-348 km 98 sentido interior")
            if st.form_submit_button("Registrar"):
                try:
                    with st.spinner("A IA está interpretando..."):
                        mostrar_resultado(pipeline.processar(texto, "interface", solicitante))
                except ValueError as e:
                    st.error(str(e))
    with col2:
        st.subheader("Ficha de ocorrência (PDF)")
        arquivo = st.file_uploader("Envie a ficha preenchida", type=["pdf"])
        if arquivo and st.button("Ler ficha com IA"):
            caminho = Path(tempfile.mkdtemp()) / arquivo.name
            caminho.write_bytes(arquivo.getvalue())
            try:
                with st.spinner("A IA está lendo a ficha..."):
                    mostrar_resultado(pipeline.processar_documento(caminho, "pdf", "interface"))
            except ErroDocumento as e:
                st.error(f"Ficha não processada: {e}")

# ---------------------------------------------------------------- aprovações
CAMPOS = ["rodovia", "km", "sentido", "tipo_veiculo", "posicao", "motivo", "vitimas", "carga_perigosa",
          "placa", "prioridade"]

with aba_aprov:
    pendentes = registro.listar_por_status("aguardando_aprovacao")
    if not pendentes:
        st.info("Nenhum pedido aguardando aprovação.")
    for r in pendentes:
        triagem = r["responsavel"].startswith("Mesa de Triagem")
        titulo = f"{ROTULO[r['prioridade']]} · {r['protocolo']} · {local(r)} · {r['resumo']}"
        with st.expander(titulo, expanded=len(pendentes) <= 3):
            if r.get("alerta_atraso_em"):
                st.warning("⏰ Prazo de aprovação estourado: a supervisão do CCO foi alertada.")
            st.markdown(f"**Destino proposto pela regra:** {r['responsavel']} — {r['motivo_destino']}")
            if triagem:
                st.warning("Falta informação ou a confiança é baixa. Corrija os campos abaixo para a regra "
                           "achar a base, ou aprove para enviar à Mesa de Triagem.")
            st.caption(f"Interpretação: {r['metodo']} · confiança {r['confianca']:.0%} · "
                       f"{r['justificativa_ia'] or ''}")
            with st.popover("Ver relato original"):
                st.text(r["texto_original"])
            with st.form(f"aprov_{r['protocolo']}"):
                c = st.columns(5)
                rodovia = c[0].text_input("Rodovia", r["rodovia"] or "")
                km = c[1].text_input("Km", "" if r["km"] is None else f"{r['km']:g}")
                sentido = c[2].text_input("Sentido", r["sentido"] or "")
                tipo = c[3].selectbox("Veículo", ia.TIPOS_VEICULO, ia.TIPOS_VEICULO.index(r["tipo_veiculo"]))
                prioridade = c[4].selectbox("Prioridade", ["alta", "media", "baixa"],
                                            ["alta", "media", "baixa"].index(r["prioridade"]))
                c2 = st.columns(4)
                posicao = c2[0].selectbox("Posição", ia.POSICOES, ia.POSICOES.index(r["posicao"]))
                vitimas = c2[1].checkbox("Vítimas", bool(r["vitimas"]))
                carga = c2[2].checkbox("Carga perigosa", bool(r["carga_perigosa"]))
                placa = c2[3].text_input("Placa", r["placa"] or "")
                motivo_rej = st.text_input("Motivo (obrigatório para rejeitar)")
                b1, b2 = st.columns(2)
                aprovar = b1.form_submit_button("✅ Aprovar e encaminhar", type="primary")
                rejeitar = b2.form_submit_button("❌ Rejeitar")
            if aprovar or rejeitar:
                try:
                    if aprovar:
                        correcoes = {"rodovia": rodovia or None, "km": km.replace(",", ".") or None,
                                     "sentido": sentido or None, "tipo_veiculo": tipo, "prioridade": prioridade,
                                     "posicao": posicao, "vitimas": vitimas, "carga_perigosa": carga,
                                     "placa": placa or None}
                        atual = {**r, "vitimas": bool(r["vitimas"]), "carga_perigosa": bool(r["carga_perigosa"]),
                                 "km": None if r["km"] is None else f"{r['km']:g}"}
                        correcoes = {k: v for k, v in correcoes.items() if v != atual.get(k)}
                        res = pipeline.aprovar(r["protocolo"], st.session_state.get("aprovador", ""), correcoes)
                        st.success(f"{res['protocolo']} aprovado → {res['responsavel']} ({res['status']}).")
                    else:
                        res = pipeline.rejeitar(r["protocolo"], st.session_state.get("aprovador", ""), motivo_rej)
                        st.info(f"{res['protocolo']} rejeitado.")
                    st.rerun()
                except pipeline.ErroAprovacao as e:
                    st.error(str(e))

# ---------------------------------------------------------------- em atendimento
with aba_atend:
    em_atendimento = registro.listar_por_status("encaminhada", "em_triagem", "erro_encaminhamento")
    if not em_atendimento:
        st.info("Nenhum atendimento em andamento.")
    for r in em_atendimento:
        with st.expander(f"{ROTULO[r['prioridade']]} · {r['protocolo']} · {local(r)} · {r['responsavel']} "
                         f"({r['status']})"):
            if r["status"] == "erro_encaminhamento":
                st.error("O e-mail não saiu; a automação tenta de novo a cada rodada.")
                continue
            with st.form(f"concl_{r['protocolo']}"):
                obs = st.text_area("O que foi feito no atendimento",
                                   placeholder="Guincho pesado chegou às 08:20, carreta removida para o pátio às 08:55...")
                if st.form_submit_button("Concluir missão e gerar relatório"):
                    try:
                        with st.spinner("A IA está redigindo o relatório..."):
                            pipeline.concluir_missao(r["protocolo"], obs, st.session_state.get("aprovador", ""))
                        st.success("Relatório gerado. Revise na aba Relatórios.")
                        st.rerun()
                    except pipeline.ErroAprovacao as e:
                        st.error(str(e))

# ---------------------------------------------------------------- relatórios
with aba_rel:
    pend_rel = registro.relatorios_pendentes()
    if not pend_rel:
        st.info("Nenhum relatório aguardando revisão.")
    for r in pend_rel:
        with st.expander(f"{r['protocolo']} · {local(r)} · gerado por {r['relatorio_metodo']}", expanded=True):
            with st.form(f"rel_{r['protocolo']}"):
                texto = st.text_area("Relatório (pode editar antes de aprovar)", r["relatorio"], height=380)
                if st.form_submit_button("✅ Aprovar e arquivar", type="primary"):
                    try:
                        res = pipeline.aprovar_relatorio(r["protocolo"], st.session_state.get("aprovador", ""), texto)
                        st.success(f"Arquivado em {res['relatorio_arquivo']}")
                        st.rerun()
                    except pipeline.ErroAprovacao as e:
                        st.error(str(e))

# ---------------------------------------------------------------- histórico
with aba_hist:
    linhas = registro.listar(200)
    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        escolha = st.selectbox("Linha do tempo de", [l["protocolo"] for l in linhas])
        r = registro.obter(escolha)
        for e in r["eventos"]:
            detalhe = e["detalhe"]
            try:
                detalhe = json.dumps(json.loads(detalhe), ensure_ascii=False)
            except (TypeError, ValueError):
                pass
            st.markdown(f"- `{e['quando']}` **{e['evento']}** {detalhe or ''}")
        if r.get("relatorio_status") == "aprovado":
            st.markdown("---")
            st.markdown(r["relatorio"])
    else:
        st.info("Nenhuma solicitação registrada ainda.")
