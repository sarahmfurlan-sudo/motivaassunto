"""O caminho único de toda solicitação.

Sprint 1: interpretar → decidir destino → registrar → encaminhar.
Sprint 2: interpretar → decidir destino → registrar → **aguardar aprovação humana** → encaminhar
          → concluir a missão → relatório gerado pela IA → **aprovação do relatório** → arquivar.

E-mail, planilha, ficha em PDF, interface e agente de voz chamam as MESMAS funções.
Nada é encaminhado sem que uma pessoa aprove (aprovar) ou recuse (rejeitar).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from . import config, documento, encaminhamento, ia, registro, roteamento
from .log import obter_logger

log = obter_logger()

# Campos que o aprovador pode corrigir antes de aprovar.
CAMPOS_CORRIGIVEIS = ("rodovia", "km", "sentido", "tipo_veiculo", "posicao", "motivo",
                      "vitimas", "carga_perigosa", "placa", "prioridade")


class ErroAprovacao(ValueError):
    pass


# ------------------------------------------------------------------ entrada
def processar(texto: str, canal: str, solicitante: str = "", origem_id: str | None = None,
              latitude: float | None = None, longitude: float | None = None,
              documento_origem: str | None = None) -> dict:
    """Interpreta, decide o destino, registra e deixa AGUARDANDO APROVAÇÃO.

    origem_id identifica a origem (Message-ID do e-mail, arquivo+linha, PDF+hash...).
    Se a mesma origem chegar de novo, nada é duplicado: devolve o protocolo já existente.
    """
    if not texto or not texto.strip():
        raise ValueError("Solicitação vazia.")

    if origem_id:
        existente = registro.buscar_por_origem(origem_id)
        if existente:
            log.info("Origem %s já registrada como %s. Ignorando.", origem_id, existente["protocolo"])
            return _resultado(existente, duplicado=True)

    dados = ia.interpretar(texto, documento=bool(documento_origem))
    destino = roteamento.decidir(dados)

    protocolo = registro.inserir({
        "canal": canal, "origem_id": origem_id, "solicitante": solicitante,
        "texto_original": texto.strip(), "documento_origem": documento_origem,
        **_campos_da_interpretacao(dados), **_campos_do_destino(destino),
        "status": "aguardando_aprovacao", "latitude": latitude, "longitude": longitude,
    })
    registro.registrar_evento(protocolo, "recebida", {"canal": canal, "solicitante": solicitante,
                                                      "origem_id": origem_id,
                                                      "documento": documento_origem})
    registro.registrar_evento(protocolo, "interpretada", {
        "metodo": dados["metodo"], "categoria": dados["categoria"], "prioridade": dados["prioridade"],
        "confianca": dados["confianca"], "justificativa": dados.get("justificativa")})
    registro.registrar_evento(protocolo, "destino_decidido", {
        "responsavel": destino.responsavel, "email": destino.email, "copias": destino.copias,
        "motivo": destino.motivo, "triagem": destino.triagem})
    registro.registrar_evento(protocolo, "aguardando_aprovacao", {"prioridade": dados["prioridade"]})
    log.info("%s | %s | %s | aguardando aprovação → %s", protocolo, canal, dados["prioridade"].upper(),
             destino.responsavel)
    return _resultado(registro.obter(protocolo))


def processar_documento(caminho: Path, canal: str = "pdf", solicitante: str = "") -> dict:
    """Ficha de ocorrência em PDF: a IA lê o documento e o fluxo segue o caminho único.

    Exceção tratada: PDF sem texto legível (ex.: digitalizado como imagem) levanta
    documento.ErroDocumento; quem chamou move o arquivo para erros/ e avisa o operador.
    """
    caminho = Path(caminho)
    texto = documento.limpar_formulario(documento.ler_pdf(caminho))
    origem = f"pdf:{caminho.name}:{hashlib.sha1(caminho.read_bytes()).hexdigest()[:12]}"
    return processar(texto, canal, solicitante, origem, documento_origem=caminho.name)


# ------------------------------------------------------------------ aprovação humana
def aprovar(protocolo: str, aprovador: str, correcoes: dict | None = None) -> dict:
    """O supervisor aprova (com ou sem correções). Só então o encaminhamento sai.

    Correções mudam os dados e a regra de encaminhamento é aplicada de novo, para o destino
    sempre corresponder aos dados aprovados. A IA não é chamada de novo.
    """
    r = _pendente(protocolo)
    if not (aprovador or "").strip():
        raise ErroAprovacao("Informe quem está aprovando.")
    dados = _dados_do_registro(r)
    correcoes = {k: v for k, v in (correcoes or {}).items() if k in CAMPOS_CORRIGIVEIS and v != dados.get(k)}
    if correcoes:
        dados.update(correcoes)
        dados = ia._normalizar(dados)      # tipos, valores permitidos e regra fixa de segurança
        dados["campos_faltantes"] = [c for c in ("rodovia", "km", "sentido") if dados.get(c) in (None, "")]
        dados["confianca"] = 1.0           # dado conferido por uma pessoa
    destino = roteamento.decidir(dados)
    registro.atualizar(r["protocolo"], **_campos_da_interpretacao(dados), **_campos_do_destino(destino),
                       aprovado_por=aprovador.strip(), aprovado_em=registro.agora())
    registro.registrar_evento(r["protocolo"], "aprovada", {"aprovador": aprovador.strip(),
                                                           "correcoes": correcoes,
                                                           "destino": destino.responsavel})
    _encaminhar(r["protocolo"], dados, destino, r["texto_original"], r["canal"])
    return _resultado(registro.obter(r["protocolo"]))


def rejeitar(protocolo: str, aprovador: str, motivo: str) -> dict:
    """O supervisor recusa. O motivo é obrigatório e fica no registro."""
    r = _pendente(protocolo)
    if not (aprovador or "").strip() or not (motivo or "").strip():
        raise ErroAprovacao("Para rejeitar, informe quem rejeita e o motivo.")
    registro.atualizar(r["protocolo"], status="rejeitada", aprovado_por=aprovador.strip(),
                       aprovado_em=registro.agora(), motivo_rejeicao=motivo.strip())
    registro.registrar_evento(r["protocolo"], "rejeitada", {"aprovador": aprovador.strip(),
                                                            "motivo": motivo.strip()})
    log.info("%s | rejeitada por %s: %s", r["protocolo"], aprovador, motivo)
    return _resultado(registro.obter(r["protocolo"]))


def verificar_aprovacoes_atrasadas(agora: datetime | None = None) -> list[str]:
    """Exceção de prazo: pedido parado na aprovação além do limite da prioridade.

    Gera um alerta (evento + e-mail à supervisão do CCO) uma única vez por pedido.
    """
    agora = agora or datetime.now()
    alertados = []
    for r in registro.listar_por_status("aguardando_aprovacao"):
        if r.get("alerta_atraso_em"):
            continue
        limite = timedelta(minutes=config.PRAZO_APROVACAO_MIN.get(r["prioridade"], 30))
        espera = agora - datetime.fromisoformat(r["criado_em"])
        if espera >= limite:
            minutos = int(espera.total_seconds() // 60)
            try:
                envio = encaminhamento.enviar(encaminhamento.montar_alerta_atraso(r, minutos))
            except Exception as e:          # o alerta não pode derrubar a rodada
                envio = {"modo": "falhou", "erro": str(e)}
            registro.atualizar(r["protocolo"], alerta_atraso_em=registro.agora())
            registro.registrar_evento(r["protocolo"], "alerta_aprovacao_atrasada",
                                      {"minutos_esperando": minutos, "envio": envio})
            log.warning("%s | aprovação atrasada (%d min, prioridade %s)", r["protocolo"], minutos,
                        r["prioridade"])
            alertados.append(r["protocolo"])
    return alertados


# ------------------------------------------------------------------ encerramento
def concluir_missao(protocolo: str, observacoes: str, quem: str = "") -> dict:
    """A base informa que o atendimento terminou. A IA redige o relatório de encerramento,
    que fica aguardando a aprovação do supervisor antes de ser arquivado."""
    from . import relatorio

    r = registro.obter(protocolo)
    if not r:
        raise ErroAprovacao("Protocolo não encontrado.")
    if r["status"] not in ("encaminhada", "em_triagem"):
        raise ErroAprovacao(f"Só é possível concluir um pedido encaminhado (status atual: {r['status']}).")
    if not (observacoes or "").strip():
        raise ErroAprovacao("Descreva o que foi feito no atendimento.")
    registro.atualizar(r["protocolo"], status="concluida", observacoes_encerramento=observacoes.strip())
    registro.registrar_evento(r["protocolo"], "concluida", {"por": quem, "observacoes": observacoes.strip()})
    texto, metodo = relatorio.gerar(registro.obter(r["protocolo"]))
    registro.atualizar(r["protocolo"], relatorio=texto, relatorio_metodo=metodo,
                       relatorio_status="aguardando_aprovacao")
    registro.registrar_evento(r["protocolo"], "relatorio_gerado", {"metodo": metodo})
    return registro.obter(r["protocolo"])


def aprovar_relatorio(protocolo: str, aprovador: str, texto_final: str | None = None) -> dict:
    """O supervisor revisa (pode editar) e aprova o relatório. Então ele é arquivado."""
    r = registro.obter(protocolo)
    if not r or r.get("relatorio_status") != "aguardando_aprovacao":
        raise ErroAprovacao("Não há relatório aguardando aprovação para esse protocolo.")
    if not (aprovador or "").strip():
        raise ErroAprovacao("Informe quem está aprovando o relatório.")
    texto = (texto_final or r["relatorio"]).strip()
    editado = texto != (r["relatorio"] or "").strip()
    pasta = config.PASTA_RELATORIOS
    arquivo = pasta / f"{r['protocolo']}.md"
    arquivo.write_text(texto + f"\n\n---\nRelatório aprovado por {aprovador.strip()} em "
                       f"{registro.agora()}.\n", encoding="utf-8")
    registro.atualizar(r["protocolo"], relatorio=texto, relatorio_status="aprovado",
                       relatorio_aprovado_por=aprovador.strip(), relatorio_arquivo=str(arquivo),
                       status="arquivada")
    registro.registrar_evento(r["protocolo"], "relatorio_aprovado", {"aprovador": aprovador.strip(),
                                                                     "editado": editado,
                                                                     "arquivo": str(arquivo)})
    return registro.obter(r["protocolo"])


# ------------------------------------------------------------------ envio e reenvio
def _encaminhar(protocolo: str, dados: dict, destino, texto: str, canal: str) -> bool:
    try:
        envio = encaminhamento.enviar(encaminhamento.montar(protocolo, dados, destino, texto, canal))
    except Exception as e:
        registro.atualizar_status(protocolo, "erro_encaminhamento")
        registro.registrar_evento(protocolo, "erro_encaminhamento", str(e))
        log.error("%s | falha ao encaminhar (nova tentativa na próxima rodada): %s", protocolo, e)
        return False
    registro.atualizar_status(protocolo, "em_triagem" if destino.triagem else "encaminhada")
    registro.registrar_evento(protocolo, "encaminhada", envio)
    log.info("%s | %s | %s → %s (%s)", protocolo, canal, dados["prioridade"].upper(),
             destino.responsavel, envio["modo"])
    return True


def reenviar_pendentes() -> list[dict]:
    """Tenta de novo os encaminhamentos JÁ APROVADOS que falharam (ex.: e-mail fora do ar)."""
    resultados = []
    for r in registro.pendentes_de_envio():
        dados = _dados_do_registro(r)
        destino = roteamento.decidir(dados)
        if _encaminhar(r["protocolo"], dados, destino, r["texto_original"], r["canal"]):
            resultados.append(_resultado(registro.obter(r["protocolo"])))
    return resultados


# ------------------------------------------------------------------ apoio
def _pendente(protocolo: str) -> dict:
    r = registro.obter((protocolo or "").strip())
    if not r:
        raise ErroAprovacao("Protocolo não encontrado.")
    if r["status"] != "aguardando_aprovacao":
        raise ErroAprovacao(f"{r['protocolo']} não está aguardando aprovação (status: {r['status']}).")
    return r


def _dados_do_registro(r: dict) -> dict:
    return {**r, "vitimas": bool(r["vitimas"]), "carga_perigosa": bool(r["carga_perigosa"]),
            "campos_faltantes": json.loads(r["campos_faltantes"] or "[]"),
            "justificativa": r["justificativa_ia"]}


def _campos_da_interpretacao(dados: dict) -> dict:
    return {
        "categoria": dados["categoria"], "tipo_veiculo": dados["tipo_veiculo"],
        "tipo_guincho": roteamento.tipo_guincho(dados["tipo_veiculo"]),
        "rodovia": dados.get("rodovia"), "km": dados.get("km"), "sentido": dados.get("sentido"),
        "posicao": dados["posicao"], "motivo": dados["motivo"],
        "vitimas": int(bool(dados["vitimas"])), "carga_perigosa": int(bool(dados["carga_perigosa"])),
        "placa": dados.get("placa"), "prioridade": dados["prioridade"], "resumo": dados["resumo"],
        "campos_faltantes": dados.get("campos_faltantes", []), "confianca": dados["confianca"],
        "justificativa_ia": dados.get("justificativa"), "metodo": dados["metodo"],
    }


def _campos_do_destino(destino) -> dict:
    return {"base_responsavel": destino.base, "responsavel": destino.responsavel,
            "email_responsavel": destino.email, "motivo_destino": destino.motivo}


def _resultado(r: dict, duplicado: bool = False) -> dict:
    return {
        "protocolo": r["protocolo"], "status": r["status"], "prioridade": r["prioridade"],
        "categoria": r["categoria"], "rodovia": r["rodovia"], "km": r["km"],
        "tipo_veiculo": r["tipo_veiculo"], "responsavel": r["responsavel"],
        "base": r["base_responsavel"], "motivo_destino": r["motivo_destino"],
        "resumo": r["resumo"], "duplicado": duplicado,
    }
