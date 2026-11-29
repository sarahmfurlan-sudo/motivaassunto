"""Relatório de encerramento do atendimento (texto operacional gerado pela IA).

Quando a base informa que a missão terminou, a IA local redige o relatório a partir do registro,
da linha do tempo e das observações de quem atendeu. O supervisor revisa, pode editar e aprova;
só então o relatório é arquivado (pipeline.aprovar_relatorio).

Governança:
- a IA recebe só os dados registrados e é instruída a não inventar nada;
- conferência automática: o texto precisa citar o protocolo e ter as seções pedidas; se não tiver,
  ou se a IA estiver fora do ar, usa-se o modelo fixo (plano B), e o registro guarda o método.
"""
from __future__ import annotations

import json

from . import config
from .log import obter_logger

log = obter_logger()

SECOES = ("Ocorrência", "Atendimento", "Linha do tempo", "Observações")

INSTRUCOES = f"""Você redige relatórios de encerramento de atendimentos de guincho em rodovia para o
Centro de Controle Operacional (CCO). Escreva em português, tom formal e objetivo, em Markdown.
Regras:
- Use SOMENTE os dados fornecidos. Não invente horários, nomes, placas, vítimas ou providências.
- Se um dado não foi informado, escreva "não informado".
- Comece com o título "# Relatório de encerramento — <protocolo>".
- Use exatamente estas seções, nesta ordem, como títulos "## ": {", ".join(SECOES)}.
- Em "Linha do tempo", liste os eventos em ordem, com data e hora como vieram.
- Em "Observações", resuma o que a equipe relatou ao concluir e aponte pendências, se houver.
- No máximo 300 palavras."""

_NOMES_EVENTO = {
    "recebida": "Solicitação recebida", "interpretada": "Relato interpretado",
    "destino_decidido": "Destino definido pela regra", "aguardando_aprovacao": "Aguardando aprovação",
    "aprovada": "Aprovada pelo supervisor", "encaminhada": "Encaminhada à base",
    "alerta_aprovacao_atrasada": "Alerta de aprovação atrasada", "concluida": "Missão concluída",
    "erro_encaminhamento": "Falha no encaminhamento", "rejeitada": "Rejeitada",
}


def _dados_para_ia(r: dict) -> dict:
    campos = ("protocolo", "criado_em", "canal", "solicitante", "documento_origem", "rodovia", "km",
              "sentido", "posicao", "tipo_veiculo", "tipo_guincho", "placa", "motivo", "prioridade",
              "resumo", "base_responsavel", "responsavel", "aprovado_por", "aprovado_em",
              "observacoes_encerramento")
    d = {c: r.get(c) for c in campos}
    d["vitimas"] = bool(r.get("vitimas"))
    d["carga_perigosa"] = bool(r.get("carga_perigosa"))
    d["linha_do_tempo"] = [{"quando": e["quando"], "evento": _NOMES_EVENTO.get(e["evento"], e["evento"])}
                           for e in r.get("eventos", [])]
    return d


def gerar(r: dict) -> tuple[str, str]:
    """Devolve (texto do relatório, método usado)."""
    if config.USAR_IA:
        try:
            texto = _gerar_com_ia(r)
            if _conferir(texto, r["protocolo"]):
                return texto, f"ia:{config.MODELO_IA}"
            log.warning("%s | relatório da IA incompleto; usando o modelo fixo.", r["protocolo"])
        except Exception as e:
            log.warning("%s | IA indisponível para o relatório (%s); usando o modelo fixo.", r["protocolo"], e)
    return modelo_fixo(r), "modelo_fixo"


def _gerar_com_ia(r: dict) -> str:
    from . import ollama

    mensagens = [{"role": "system", "content": INSTRUCOES},
                 {"role": "user", "content": "Dados do atendimento (JSON):\n"
                  + json.dumps(_dados_para_ia(r), ensure_ascii=False, indent=1)}]
    resposta = ollama.chat(mensagens, timeout=max(config.IA_TIMEOUT, 180))
    return (resposta.get("content") or "").strip()


def _conferir(texto: str, protocolo: str) -> bool:
    return protocolo in texto and all(f"## {s}" in texto for s in SECOES)


LEGIVEL = {"caminhao": "caminhão", "onibus": "ônibus", "utilitario": "utilitário", "leve": "carro leve",
           "pane_mecanica": "pane mecânica", "pane_eletrica": "pane elétrica", "colisao": "colisão",
           "faixa_de_rolamento": "faixa de rolamento", "area_de_escape": "área de escape",
           "nao_informado": "não informado", "media": "média", "pane_seca": "pane seca"}


def modelo_fixo(r: dict) -> str:
    d = _dados_para_ia(r)
    v = lambda x: LEGIVEL.get(x, x) if x not in (None, "") else "não informado"  # noqa: E731
    km = f"{d['km']:g}" if isinstance(d["km"], (int, float)) else "não informado"
    linhas = [
        f"# Relatório de encerramento — {d['protocolo']}", "",
        "## Ocorrência",
        f"- Local: {v(d['rodovia'])}, km {km}, sentido {v(d['sentido'])} ({v(d['posicao'])})",
        f"- Veículo: {v(d['tipo_veiculo'])}, placa {v(d['placa'])}; motivo: {v(d['motivo'])}",
        f"- Prioridade: {v(d['prioridade'])}; vítimas: {'sim' if d['vitimas'] else 'não'}; "
        f"carga perigosa: {'sim' if d['carga_perigosa'] else 'não'}",
        f"- Resumo: {v(d['resumo'])}", "",
        "## Atendimento",
        f"- Solicitado por {v(d['solicitante'])} via {v(d['canal'])}"
        + (f" (ficha {d['documento_origem']})" if d["documento_origem"] else ""),
        f"- Aprovado por {v(d['aprovado_por'])} em {v(d['aprovado_em'])}",
        f"- Atendido por {v(d['responsavel'])} ({v(d['base_responsavel'])}), guincho {v(d['tipo_guincho'])}", "",
        "## Linha do tempo",
        *[f"- {e['quando']} — {e['evento']}" for e in d["linha_do_tempo"]], "",
        "## Observações",
        v(d["observacoes_encerramento"]),
    ]
    return "\n".join(linhas)
