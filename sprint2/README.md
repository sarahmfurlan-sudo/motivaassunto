# Guincho: receber, entender e encaminhar

**Challenge Motiva × FIAP · Sprint 1 — Fundamentos da interação e da plataforma · Sprint 2 — Automatizar uma tarefa de campo**

Automação do caminho de uma **solicitação de guincho** em rodovia: da chegada (e-mail ou
planilha) até o **registro estruturado** e o **encaminhamento automático** à base responsável,
usando IA para interpretar o relato livre do agente de campo. Inclui as funções que o
**agente de voz** vai chamar nas próximas sprints.

> User stories atendidas (persona *Agente de Inspeção de Tráfego*): **1 – Registrar ocorrência**,
> **3 – Informar localização e condições** e **6 – Solicitar apoio**; consulta de status
> prepara a **4 – Consultar recursos acionados**.

## Sprint 2 — a tarefa de ponta a ponta

A solicitação de guincho agora vai **do relato ao relatório arquivado**: o pedido chega (e-mail,
planilha, **ficha em PDF**, **interface web** ou agente de voz), a IA interpreta, a regra decide o
destino, **o supervisor aprova** (podendo corrigir), o encaminhamento sai, a base conclui a missão,
**a IA redige o relatório de encerramento** e o supervisor aprova antes de arquivar.

| Requisito da Sprint 2 | Onde |
|---|---|
| Regra de decisão | Destino por rodovia + km + tipo de guincho (`roteamento.py`); prioridade ALTA fixa para vítima, carga perigosa ou faixa obstruída (`ia.py`); prazo de aprovação por prioridade (`pipeline.py`) |
| Exceções tratadas | PDF sem texto, IA fora do ar, dado faltando, aprovação atrasada, e-mail fora do ar, duplicidade, relatório incompleto — tabela em [`docs/fluxo-sprint2.md`](docs/fluxo-sprint2.md) |
| IA lendo documento de campo | Ficha de ocorrência em PDF: `guincho/documento.py` + `ia.interpretar(..., documento=True)` |
| IA gerando texto operacional | Relatório de encerramento: `guincho/relatorio.py` |
| Aprovação humana antes da ação final | `pipeline.aprovar` / `pipeline.rejeitar` (encaminhamento) e `pipeline.aprovar_relatorio` (arquivamento) |
| Disparo pela interface ou pelo agente | `interface/app.py` (Streamlit) e `agente_voz.py` (`registrar_solicitacao_guincho`, `concluir_missao`) |
| Desenho do fluxo | [`docs/fluxo-sprint2.md`](docs/fluxo-sprint2.md) |
| Estimativa de ganho | [`docs/ganho.md`](docs/ganho.md): 16,9 → 8,1–9,1 min por solicitação (−46% a −52%); trabalho humano ativo 16,9 → 4 min (−76%), nas premissas descritas |
| Decisão de arquitetura | [`docs/adr/ADR-002-aprovacao-humana-antes-da-acao.md`](docs/adr/ADR-002-aprovacao-humana-antes-da-acao.md) |

```
E-mail / Planilha / Ficha PDF / Interface / Voz
   └─► IA interpreta ─► regra decide o destino ─► [APROVAÇÃO HUMANA] ─► e-mail à base
                                                   │ corrige → regra de novo
                                                   └ rejeita (motivo)
   base conclui ─► IA redige o relatório ─► [APROVAÇÃO HUMANA] ─► relatório arquivado
```

### Interface

```bash
python -m guincho interface        # abre no navegador (http://localhost:8501)
```

Abas: **Nova solicitação** (relato ou ficha em PDF), **Aprovações** (corrigir, aprovar, rejeitar),
**Em atendimento** (concluir a missão), **Relatórios** (revisar, editar e aprovar o texto da IA) e
**Histórico** (linha do tempo de cada protocolo). Fichas de exemplo em `exemplos/ficha_ocorrencia_*.pdf`
(a `03_digitalizada` demonstra a exceção de PDF sem texto).

### Linha de comando da Sprint 2

```bash
python -m guincho pdf exemplos/ficha_ocorrencia_01.pdf
python -m guincho pendentes
python -m guincho aprovar GUI-20261129-0001 "Sup. Ana"
python -m guincho rejeitar GUI-20261129-0002 "Sup. Ana" "pedido duplicado"
python -m guincho concluir GUI-20261129-0001 "Guincho chegou às 08:20 e removeu a carreta às 08:55"
python -m guincho aprovar-relatorio GUI-20261129-0001 "Sup. Ana"
python -m guincho medir            # tempo da parte automática com os exemplos
```

## O que funciona (Sprint 1)

| Requisito da sprint | Onde |
|---|---|
| Captura automática por **e-mail** (IMAP, não lidos; anexos CSV/XLSX também) | `guincho/captura_email.py` |
| Captura automática por **arquivo** (CSV ou Excel na pasta `entrada/`) | `guincho/captura_arquivo.py` |
| **IA classifica** e **extrai** os dados (modelo local via Ollama, com resposta em JSON) | `guincho/ia.py` + `guincho/ollama.py` |
| **Registro estruturado** com protocolo e linha do tempo | `guincho/registro.py` (SQLite) |
| **Encaminhamento automático** ao responsável por e-mail | `guincho/roteamento.py` + `guincho/encaminhamento.py` |
| **Função para o agente de voz** (function calling) | `guincho/agente_voz.py` + simulador em `guincho/simulador_voz.py` |

Desenho do processo antes e depois: [`docs/processo-antes-depois.md`](docs/processo-antes-depois.md).
Decisão de arquitetura: [`docs/adr/ADR-001-ia-interpreta-regra-decide.md`](docs/adr/ADR-001-ia-interpreta-regra-decide.md).

## Como funciona

```
E-mail ─┐
Planilha ┼─► pipeline.processar ─► IA interpreta ─► regra de encaminhamento ─► registro ─► e-mail ao responsável
Voz ────┘        (caminho único)    (classifica,      (tabela responsaveis.csv)   (protocolo +
                                     extrai, prioriza)                             eventos)
```

1. **Captura.** A cada 30 s, a automação lê os e-mails não lidos e os arquivos da pasta `entrada/`.
   Cada origem tem um identificador (Message-ID, arquivo + linha), então nada é registrado duas vezes.
2. **Interpretação (IA).** Um modelo de IA que roda no próprio computador (Qwen 2.5, via Ollama,
   gratuito e sem limite de uso) recebe o relato e responde em JSON, com os campos: categoria (guincho/outro), tipo de veículo,
   rodovia (normalizada: "Bandeirantes" → SP-348), km, sentido, posição na via, motivo, vítimas,
   carga perigosa, placa, prioridade, resumo, campos faltantes, confiança e justificativa.
3. **Encaminhamento (regra, sem IA).** A tabela `dados/responsaveis.csv` diz qual base atende cada
   trecho de cada rodovia, para guincho leve ou pesado (caminhão/ônibus). Vai para a
   **Mesa de Triagem do CCO** quando: não é guincho, falta rodovia ou km, a confiança é menor que 60%
   ou o trecho não está cadastrado. **Com vítima**, a Supervisão de APH recebe cópia.
4. **Registro.** Tabela `solicitacoes` (todos os campos + destino + método usado) e tabela `eventos`
   (recebida → interpretada → destino_decidido → encaminhada), para rastreabilidade.
5. **E-mail ao responsável** com protocolo, prioridade, local, situação, campos faltantes,
   justificativa da IA e o relato original.

### Uso da IA e governança

- **Saída estruturada:** o modo JSON do Ollama garante uma resposta em JSON válido; os campos e valores
  permitidos vão nas instruções, com um exemplo, e o código confere e corrige cada campo antes de usar.
- **Custo zero e dados locais:** o modelo roda na máquina; nenhum relato sai para serviços externos.
- **A IA não inventa e não decide destino:** instruída a usar só o texto; o destino é regra.
- **Confiança e campos faltantes** desviam casos duvidosos para validação humana.
- **Regras de segurança fixas:** vítima, carga perigosa ou faixa obstruída = prioridade ALTA, sempre.
- **Plano B:** com o Ollama fechado ou a IA desligada, regras simples interpretam; o registro guarda o método.
- **Agente de voz:** registrar exige `confirmado_pelo_usuario=true`, atendendo ao critério da Motiva
  de confirmação explícita antes de ações críticas.

> Os responsáveis, bases, telefones e e-mails da tabela são **fictícios**. A Motiva não definiu
> responsáveis no material do desafio (o processamento no CCO é outro projeto); a tabela representa
> a regra que a operação manteria.

## Instalação

Requer Python 3.10 ou mais novo.

```bash
git clone <url-do-repositorio>
cd guincho-motiva
python -m venv .venv
# Windows: .venv\Scripts\activate    |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # Windows: copy .env.example .env
```

**IA local (gratuita):** instale o Ollama (https://ollama.com/download) e baixe o modelo uma vez:

```bash
ollama pull qwen2.5:3b
```

O modelo tem cerca de 2 GB e roda em computadores com 8 GB de RAM. Com o Ollama fechado, a
automação continua funcionando pelo plano B por regras.

Preencha o `.env`:

| Variável | Para quê |
|---|---|
| `USAR_IA`, `MODELO_IA` | IA local ligada (`sim`) e o modelo do Ollama (`qwen2.5:3b`). |
| `IMAP_*` | Caixa que **recebe** os pedidos. No Gmail: verificação em 2 etapas + **Senha de app**. |
| `SMTP_*` | Conta que **envia** os encaminhamentos (pode ser a mesma do Gmail, mesma senha de app). Sem SMTP, os e-mails ficam em `saida/emails/*.eml`. |
| `EMAIL_DEMO_PARA` | Modo demonstração: recebe todos os encaminhamentos (os responsáveis são fictícios). |

## Uso

```bash
python -m guincho iniciar          # roda sem parar (e-mail + pasta a cada 30 s)
python -m guincho uma-vez          # uma verificação e sai
python -m guincho texto "Carreta quebrada na faixa da direita, SP-348 km 98 sentido interior"
python -m guincho listar           # últimas solicitações
python -m guincho ver GUI-20261012-0001   # registro completo + linha do tempo
python -m guincho voz              # simulador do agente de voz (precisa do Ollama aberto)
python -m guincho diagnostico-ia   # mede o tempo e mostra a resposta crua da IA local
python -m pytest                   # testes automáticos (25: Sprint 1 + Sprint 2)
```

Para testar a captura por arquivo, copie `exemplos/ocorrencias_turno.csv` ou
`exemplos/ocorrencias_planilha.xlsx` para `entrada/`. A coluna com o texto pode se chamar
`relato`, `texto`, `descricao`, `ocorrencia` ou `mensagem`; `solicitante` e `data_hora` são opcionais.

## Função para o agente de voz

```python
from guincho.agente_voz import FERRAMENTAS, executar_ferramenta

# FERRAMENTAS descreve as funções (nome, descrição, parâmetros) para o LLM.
# Quando o modelo pedir uma ferramenta:
executar_ferramenta("registrar_solicitacao_guincho", {
    "relato": "Carreta com pane na faixa da direita, SP-348 km 98 sentido interior",
    "solicitante": "Insp. Marina", "confirmado_pelo_usuario": True,
})
# {'ok': True, 'protocolo': 'GUI-20261012-0004', 'status': 'aguardando_aprovacao', ...,
#  'mensagem_para_falar': 'Registrei o protocolo final 0 0 0 4, prioridade alta, em SP-348
#   quilômetro 98. Está aguardando a aprovação do supervisor para seguir para Equipe Guincho
#   Pesado Campinas.'}

executar_ferramenta("concluir_missao", {
    "protocolo": "GUI-20261012-0004", "observacoes": "Carreta removida para o pátio às 08:55",
    "confirmado_pelo_usuario": True,
})   # a IA redige o relatório, que vai para aprovação do supervisor

executar_ferramenta("consultar_solicitacao", {"protocolo": "GUI-20261012-0004"})
```

`registrar_solicitacao_guincho` usa o **mesmo caminho** do e-mail e da planilha. As respostas
trazem `mensagem_para_falar`, curta e pronta para virar áudio na Sprint 2.

## Estrutura

```
guincho/            código
  __main__.py       linha de comando
  pipeline.py       caminho único: interpretar → decidir → registrar → encaminhar
  ia.py             interpretação pela IA (+ plano B)
  ollama.py         conexão com a IA local
  roteamento.py     regra de encaminhamento
  registro.py       banco SQLite e eventos
  encaminhamento.py e-mail ao responsável
  captura_email.py  captura IMAP
  captura_arquivo.py captura CSV/Excel
  agente_voz.py     funções para o agente de voz
  simulador_voz.py  demonstração de function calling
  documento.py      leitura da ficha de ocorrência em PDF (Sprint 2)
  relatorio.py      relatório de encerramento gerado pela IA (Sprint 2)
  medicao.py        mede o tempo da parte automática (Sprint 2)
interface/app.py    interface web: disparo, aprovações, encerramento e relatórios (Sprint 2)
scripts/            gera as fichas de exemplo em PDF
dados/responsaveis.csv   quem atende cada trecho (editável)
exemplos/                e-mail e planilhas de exemplo
docs/                    processo antes/depois e ADR
tests/                   testes automáticos (rodam sem IA e sem e-mail)
```

## Limitações e próximos passos

- Localização por **km informado**; o GPS (`latitude`/`longitude`) já é aceito e gravado, mas
  ainda não é convertido em trecho.
- Ficha fotografada ou digitalizada ainda não é lida (exceção tratada: vai para `erros/`); o
  próximo passo é OCR ou um modelo de visão local.
- A interface roda localmente, sem login; a identificação do supervisor é o nome digitado.
- Os tempos do processo manual em `docs/ganho.md` são premissas e precisam ser medidos na operação.
- Próximas sprints: voz real (speech-to-text e text-to-speech), status intermediários da missão pelo
  agente de guincho (a caminho, no local) e integração com o painel do grupo.
