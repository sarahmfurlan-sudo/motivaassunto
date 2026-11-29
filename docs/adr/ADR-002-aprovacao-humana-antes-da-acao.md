# ADR-002 — Aprovação humana antes do encaminhamento e do arquivamento

**Status:** aceito · Sprint 2

## Contexto
Na Sprint 1, o encaminhamento à base saía automaticamente depois da regra. A Motiva pede que a
decisão final seja humana e que ações críticas tenham confirmação explícita. Na Sprint 2, a IA
também passa a redigir o relatório de encerramento, que vira documento da operação.

## Decisão
1. Toda solicitação para em **aguardando_aprovacao**. O e-mail ao responsável só sai em
   `pipeline.aprovar`, que exige o nome de quem aprova. O supervisor pode corrigir campos; a regra
   de encaminhamento roda de novo com os dados corrigidos (a IA não é chamada de novo).
2. Rejeitar exige motivo.
3. Pedido parado além do prazo da prioridade gera um alerta à supervisão do CCO (uma vez).
4. O relatório gerado pela IA fica em revisão; só é arquivado em `pipeline.aprovar_relatorio`.

## Consequências
- Nenhum acionamento ou documento oficial sai sem uma pessoa responsável registrada.
- Custo: o tempo de revisão do supervisor (cerca de 1 minuto por pedido; ver `docs/ganho.md`).
  O prazo com alerta evita que a aprovação vire gargalo em pedidos de prioridade alta.
- O agente de voz informa ao inspetor que o pedido está aguardando aprovação.
