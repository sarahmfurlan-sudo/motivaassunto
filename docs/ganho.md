# Estimativa de ganho em relação ao processo manual

**Natureza dos números:** os tempos do processo manual são **premissas do grupo**, baseadas no fluxo
"Contexto – Atual" apresentado pela Motiva (inspetor relata ao CCO, operador redigita, escolhe a base
e aciona por telefone). Eles precisam ser validados com a operação real. O tempo da parte automática
é **medido** com `python -m guincho medir`.

## Tempo por solicitação

| Etapa | Manual (premissa) | Automatizado |
|---|---|---|
| Inspetor relata (rádio/telefone × fala ou ficha) | 2 min | 1 min |
| Operador redigita a ocorrência | 3 min | 0 (IA interpreta) |
| Ligação de volta por dado faltante (em ~30% dos casos, 3 min cada) | 0,9 min | 0 (campos faltantes apontados; supervisor corrige na aprovação) |
| Escolher a base que atende o trecho | 1 min | 0 (regra) |
| Acionar a base (telefone/mensagem) | 2 min | 0 (e-mail automático após aprovar) |
| Revisar e aprovar o pedido | — | 1 min |
| Redigir o relatório de encerramento | 8 min | 0 (IA redige) |
| Revisar e aprovar o relatório | — | 2 min |
| **Total por solicitação** | **16,9 min** | **4 min** |

Parte automática medida (interpretação + regra + registro, até a proposta de aprovação):
**0,02 s por pedido** em média com o plano B por regras, nos 7 exemplos do repositório (5 da
planilha e 2 fichas em PDF). Com a IA local (Qwen 2.5 3B no Ollama, sem placa de vídeo), a
interpretação leva alguns segundos por pedido; rode `python -m guincho medir` com `USAR_IA=sim`
para medir na sua máquina. Em todos os casos, é desprezível perto do tempo das pessoas.

## Ganho

- **12,9 minutos a menos por solicitação (−76%)**, nas premissas acima.
- Com **40 solicitações de guincho por dia** num CCO (premissa de volume), são cerca de
  **8,6 horas de trabalho por dia**, o equivalente a um turno inteiro de operador.
- Ganhos que não entram na conta de tempo: o inspetor não manuseia rádio ou celular para ditar
  dados (segurança), a base certa é escolhida sempre pela mesma regra, cada decisão fica na linha do
  tempo com nome e horário, e o relatório sai padronizado.

## Como validar com a operação
1. Cronometrar 20 atendimentos reais no processo atual (relato → acionamento → relatório).
2. Rodar a automação em paralelo (sombra) nos mesmos casos e medir o tempo de aprovação.
3. Trocar as premissas desta tabela pelos tempos medidos.
