"""Funções que o agente de voz chama.

O agente de voz entende a fala; para AGIR, ele chama estas funções (function calling /
tool use). Elas usam o mesmo caminho do e-mail e da planilha (pipeline.processar).

- FERRAMENTAS: nome, descrição e parâmetros (JSON Schema) de cada função — o LLM lê isso para
  decidir quando chamar. É o formato usado por Ollama, OpenAI e similares (dentro de "function").
- executar_ferramenta(nome, argumentos): o "despachante" que o agente usa.
- As respostas trazem 'mensagem_para_falar', curta, pronta para virar áudio.

Governança (critérios de aceite da Motiva): registrar é ação crítica, então a função exige
'confirmado_pelo_usuario=True' — o agente precisa repetir os dados e ouvir um "sim" antes.
Sprint 2: o registro fica AGUARDANDO APROVAÇÃO do supervisor; o encaminhamento só sai depois
dela. Ao concluir a missão, a IA redige o relatório, que também passa por aprovação.
"""
from __future__ import annotations

from . import pipeline, registro

FERRAMENTAS = [
    {
        "name": "registrar_solicitacao_guincho",
        "description": (
            "Registra uma solicitação de guincho relatada por um agente em campo. O pedido fica "
            "aguardando a aprovação do supervisor e, aprovado, é encaminhado à base responsável. "
            "ANTES de chamar, repita para o usuário o local "
            "(rodovia, km, sentido) e o tipo de veículo e peça confirmação. Só chame com "
            "confirmado_pelo_usuario=true depois de um 'sim' explícito."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relato": {"type": "string",
                           "description": "O relato completo do usuário, com as palavras dele."},
                "solicitante": {"type": "string", "description": "Nome ou matrícula de quem fala."},
                "confirmado_pelo_usuario": {"type": "boolean"},
                "latitude": {"type": "number", "description": "GPS do dispositivo, se houver."},
                "longitude": {"type": "number"},
            },
            "required": ["relato", "confirmado_pelo_usuario"],
        },
    },
    {
        "name": "concluir_missao",
        "description": "Informa que o atendimento de uma solicitação terminou. A IA redige o relatório "
                       "de encerramento, que vai para aprovação do supervisor. Antes de chamar, repita o "
                       "protocolo e o que foi feito e peça confirmação.",
        "parameters": {
            "type": "object",
            "properties": {
                "protocolo": {"type": "string"},
                "observacoes": {"type": "string",
                                "description": "O que foi feito: chegada, remoção, destino do veículo..."},
                "confirmado_pelo_usuario": {"type": "boolean"},
            },
            "required": ["protocolo", "observacoes", "confirmado_pelo_usuario"],
        },
    },
    {
        "name": "consultar_solicitacao",
        "description": "Consulta status, prioridade e responsável de uma solicitação pelo protocolo "
                       "(ex.: GUI-20261012-0003).",
        "parameters": {
            "type": "object",
            "properties": {"protocolo": {"type": "string"}},
            "required": ["protocolo"],
        },
    },
]

_STATUS_FALADO = {
    "aguardando_aprovacao": "aguardando a aprovação do supervisor",
    "rejeitada": "rejeitada pelo supervisor",
    "concluida": "concluída, com o relatório em revisão",
    "arquivada": "concluída e arquivada",
    "encaminhada": "encaminhada",
    "em_triagem": "em validação na mesa do CCO",
    "erro_encaminhamento": "registrada, mas o encaminhamento falhou; o CCO foi avisado pelo log",
}


def _protocolo_falado(p: str) -> str:
    return "final " + " ".join(p[-4:])  # "final 0 0 0 3" — fácil de ouvir e repetir


def registrar_solicitacao_guincho(relato: str, confirmado_pelo_usuario: bool, solicitante: str = "",
                                  latitude: float | None = None, longitude: float | None = None) -> dict:
    if not confirmado_pelo_usuario:
        return {"ok": False, "erro": "confirmacao_pendente",
                "mensagem_para_falar": "Antes de registrar, confirme: os dados estão corretos?"}
    r = pipeline.processar(relato, "voz", solicitante or "agente_de_voz", None, latitude, longitude)
    local = f"{r['rodovia']} quilômetro {r['km']:g}" if r["km"] is not None else "local a confirmar"
    fala = (f"Registrei o protocolo {_protocolo_falado(r['protocolo'])}, prioridade {r['prioridade']}, "
            f"em {local}. Está aguardando a aprovação do supervisor para seguir para {r['responsavel']}.")
    return {"ok": True, **r, "mensagem_para_falar": fala}


def concluir_missao(protocolo: str, observacoes: str, confirmado_pelo_usuario: bool) -> dict:
    if not confirmado_pelo_usuario:
        return {"ok": False, "erro": "confirmacao_pendente",
                "mensagem_para_falar": "Antes de concluir, confirme o protocolo e o que foi feito."}
    r = pipeline.concluir_missao(protocolo.strip(), observacoes, "agente_de_voz")
    return {"ok": True, "protocolo": r["protocolo"], "status": r["status"],
            "relatorio_status": r["relatorio_status"],
            "mensagem_para_falar": f"Missão do protocolo {_protocolo_falado(r['protocolo'])} concluída. "
                                   "O relatório foi gerado e está com o supervisor para aprovação."}


def consultar_solicitacao(protocolo: str) -> dict:
    r = registro.obter(protocolo.strip())
    if not r:
        return {"ok": False, "erro": "nao_encontrado",
                "mensagem_para_falar": "Não encontrei esse protocolo. Pode repetir?"}
    fala = (f"O protocolo {_protocolo_falado(r['protocolo'])} está {_STATUS_FALADO.get(r['status'], r['status'])}, "
            f"prioridade {r['prioridade']}, com {r['responsavel']}.")
    return {"ok": True, "protocolo": r["protocolo"], "status": r["status"],
            "prioridade": r["prioridade"], "responsavel": r["responsavel"],
            "linha_do_tempo": r["eventos"], "mensagem_para_falar": fala}


_FUNCOES = {"registrar_solicitacao_guincho": registrar_solicitacao_guincho,
            "concluir_missao": concluir_missao,
            "consultar_solicitacao": consultar_solicitacao}


def executar_ferramenta(nome: str, argumentos: dict) -> dict:
    if nome not in _FUNCOES:
        return {"ok": False, "erro": f"ferramenta desconhecida: {nome}"}
    try:
        return _FUNCOES[nome](**argumentos)
    except pipeline.ErroAprovacao as e:     # exceção de negócio: o agente fala o motivo
        return {"ok": False, "erro": str(e), "mensagem_para_falar": str(e)}
    except Exception as e:
        return {"ok": False, "erro": str(e),
                "mensagem_para_falar": "Não consegui concluir agora. Tente de novo ou fale com o CCO."}
