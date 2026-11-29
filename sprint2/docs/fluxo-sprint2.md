# Fluxo da Sprint 2 — solicitação de guincho de ponta a ponta

Tarefa automatizada: **atendimento de uma solicitação de guincho**, do relato de campo até o
relatório de encerramento arquivado. Evolui a Sprint 1 (captura → IA interpreta → regra decide →
registro → encaminhamento) com quatro peças novas: **ficha de ocorrência em PDF lida pela IA**,
**aprovação humana antes do encaminhamento**, **relatório de encerramento gerado pela IA** (também
aprovado por uma pessoa) e **interface web** para disparar e acompanhar o fluxo.

## Fluxo

```mermaid
flowchart TD
    subgraph Disparo
      E1[E-mail]
      E2[Planilha CSV/Excel]
      E3[Ficha de ocorrência PDF]
      E4[Interface web]
      E5[Agente de voz<br/>registrar_solicitacao_guincho]
    end
    E1 & E2 & E4 & E5 --> P[Caminho único<br/>pipeline.processar]
    E3 --> D{PDF tem texto?}
    D -- não: foto/digitalizado --> X1[Exceção: arquivo vai para erros/<br/>operador registra à mão]
    D -- sim --> L[Limpa o formulário<br/>só opções marcadas] --> P
    P --> IA[IA local interpreta<br/>classifica, extrai, prioriza]
    IA -- Ollama fora do ar --> PB[Exceção: plano B por regras]
    IA --> R
    PB --> R{Regra de encaminhamento<br/>rodovia + km + tipo de veículo}
    R -- trecho cadastrado e dados completos --> B[Destino: base do trecho]
    R -- falta km/rodovia, confiança baixa,<br/>trecho sem base ou não é guincho --> T[Destino: Mesa de Triagem do CCO]
    B & T --> A[[Aguardando aprovação humana]]
    A -- passou do prazo da prioridade --> AL[Exceção: alerta à supervisão do CCO]
    A -- supervisor corrige campos --> R
    A -- rejeita com motivo --> REJ[Rejeitada]
    A -- aprova --> ENV[E-mail ao responsável<br/>com protocolo]
    ENV -- e-mail fora do ar --> FIL[Exceção: fila de reenvio<br/>a cada rodada]
    FIL --> ENV
    ENV --> AT[Em atendimento]
    AT -- base conclui a missão --> REL[IA redige o relatório<br/>de encerramento]
    REL -- IA fora do ar ou texto incompleto --> MF[Exceção: modelo fixo]
    REL & MF --> AR[[Supervisor revisa, edita e aprova]]
    AR --> ARQ[(Relatório arquivado<br/>+ linha do tempo)]
```

## Estados de uma solicitação

```mermaid
stateDiagram-v2
    [*] --> aguardando_aprovacao: interpretada e destino decidido
    aguardando_aprovacao --> rejeitada: supervisor rejeita (motivo obrigatório)
    aguardando_aprovacao --> encaminhada: supervisor aprova (base do trecho)
    aguardando_aprovacao --> em_triagem: supervisor aprova (Mesa de Triagem)
    aguardando_aprovacao --> erro_encaminhamento: aprovada, mas o e-mail falhou
    erro_encaminhamento --> encaminhada: reenvio automático
    encaminhada --> concluida: base conclui; IA gera o relatório
    em_triagem --> concluida
    concluida --> arquivada: supervisor aprova o relatório
    rejeitada --> [*]
    arquivada --> [*]
```

## Regras de decisão

| Regra | Onde |
|---|---|
| Destino por rodovia, trecho de km e tipo de guincho (leve ou pesado) | `dados/responsaveis.csv` + `guincho/roteamento.py` |
| Vai para a Mesa de Triagem se: não é guincho, falta rodovia ou km, confiança < 60% ou trecho sem base | `guincho/roteamento.py` |
| Vítima, carga perigosa ou faixa obstruída = prioridade ALTA, diga a IA o que disser | `guincho/ia.py` (`_normalizar`) |
| Com vítima, a Supervisão de APH recebe cópia | `guincho/roteamento.py` |
| Prazo de aprovação: 5 min (alta), 15 min (média), 30 min (baixa) | `.env` + `pipeline.verificar_aprovacoes_atrasadas` |

## Exceções tratadas

| Exceção | Tratamento |
|---|---|
| Ficha em PDF sem texto (foto ou digitalização) | Não interpreta; move para `erros/` e avisa o operador |
| IA local fora do ar ou resposta inválida | Plano B por regras; o registro guarda o método |
| Dado essencial faltando ou confiança baixa | Destino Mesa de Triagem; o supervisor pode corrigir antes de aprovar, e a regra roda de novo |
| Aprovação parada além do prazo | Alerta (evento + e-mail) à supervisão do CCO, uma vez por pedido |
| Rejeição sem motivo ou aprovação sem nome | Bloqueada: o registro precisa dizer quem decidiu e por quê |
| Servidor de e-mail fora do ar | Status `erro_encaminhamento` e reenvio automático a cada rodada |
| Mesmo e-mail, linha de planilha ou ficha recebida de novo | Não duplica: devolve o protocolo existente |
| Relatório da IA sem as seções ou sem o protocolo | Descartado; usa o modelo fixo |

## Onde está a decisão humana

Duas aprovações: **antes do encaminhamento** (o pedido só sai depois que o supervisor aprova,
podendo corrigir os dados) e **antes de arquivar o relatório** (o supervisor revisa e pode editar o
texto da IA). Toda decisão fica na linha do tempo, com nome e horário.
