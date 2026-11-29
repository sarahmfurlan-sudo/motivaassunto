# Estimativa de ganho em relação ao processo manual — Sprint 2

## Medição observada em 28/11/2026

Teste local com Qwen 2.5:3b via Ollama, 100% CPU, contexto de 4096 tokens e modelo ocupando 2,2 GB, conforme `ollama ps`. Os horários foram obtidos dos logs e das gravações originais da demonstração, não do vídeo editado.

| Evento | Horário |
|---|---|
| Primeiro log da execução do lote | 21:52:43 |
| Primeira ficha válida registrada | 21:54:39 |
| Segunda ficha válida registrada | 21:55:34 |
| Ficha digitalizada sem texto rejeitada | 21:55:34 |
| Última solicitação registrada | 22:00:30 |
| Missão de demonstração concluída | 22:07:27 |
| Gravação com relatório gerado | Por volta de 22:10–22:11 |

- Janela observada do processamento: 7 min 47 s, com sete solicitações registradas (dois PDFs e cinco linhas CSV) e uma ficha inválida tratada.
- Média efetiva do lote: aproximadamente 66,7 s por solicitação válida, incluindo a sobrecarga e a exceção. Não corresponde ao tempo isolado de inferência.
- Geração de um relatório: aproximadamente 3–4 min, estimados a partir da conclusão da missão e da gravação seguinte. Não há cronometragem isolada da geração.
- A interface identificou Qwen 2.5:3b como responsável pela interpretação da primeira ficha e pela geração do relatório. Não foi verificado o método individual dos outros seis pedidos.
- O comando `python -m guincho medir` não foi executado nesta medição; ele permanece disponível para um benchmark controlado. O benchmark anterior com regras (0,02 s por pedido, informado na documentação original) não representa o desempenho da IA.

## Tempo por solicitação

Os tempos manuais e os tempos de interação humana abaixo são premissas adotadas no projeto, ainda não validadas com a operação real da Motiva. Os tempos automáticos são aproximações do teste acima.

| Etapa | Manual (premissa) | Automatizado |
|---|---:|---:|
| Inspetor relata | 2 min | 1 min |
| Operador redigita a ocorrência | 3 min | 0 |
| Ligação de volta por dado faltante | 0,9 min | 0* |
| Escolher a base | 1 min | 0 |
| Acionar a base | 2 min | 0 |
| Interpretar, aplicar regra e registrar | — | 1,11 min |
| Revisar e aprovar pedido | — | 1 min |
| Redigir relatório de encerramento | 8 min | 3–4 min |
| Revisar e aprovar relatório | — | 2 min |
| **Total estimado** | **16,9 min** | **8,1–9,1 min** |

\* Supõe que os dados faltantes sejam resolvidos durante a revisão; casos que exigem contato adicional podem aumentar o tempo.

## Ganho estimado

- Redução do tempo operacional sequencial: aproximadamente 7,8–8,8 min por solicitação (46%–52%).
- Trabalho humano estimado: 4 min contra 16,9 min no processo manual, uma redução potencial de 76% de trabalho ativo, se a espera da IA não exigir dedicação exclusiva. Não equivale a uma redução de 76% no tempo total.
- Para 40 solicitações por dia (volume hipotético), a redução acumulada do tempo sequencial seria de aproximadamente 5,2–5,9 horas, não necessariamente horas de mão de obra economizadas.
- Outros benefícios: tratamento de exceções, rastreabilidade, padronização dos relatórios e aprovação humana antes do encaminhamento e do arquivamento.

## Limitações do teste e próximos passos

O teste foi demonstrativo, com dados de exemplo e atendimento simulado. Os tempos não incluem a duração física do atendimento na rodovia e não representam uma medição de produtividade real da Motiva. O teste identificou oportunidades de melhoria na consistência dos campos revisados pelo operador, incluindo o indicador de vítimas, e na descrição da aprovação humana no relatório gerado. A validação da qualidade dos registros deve ser realizada separadamente da medição de desempenho. O vídeo demonstrativo contém cortes nos períodos de espera e não deve ser utilizado como referência de duração total.

1. Cronometrar 20 atendimentos reais no processo manual.
2. Medir a automação em paralelo, incluindo tempos de aprovação, geração e correções.
3. Executar `python -m guincho medir` com IA ativa para obter média e máximo por solicitação em ambiente controlado.
4. Atualizar as premissas e avaliar a otimização do modelo local sem comprometer a qualidade.
