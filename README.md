# DM-Compras — Agentes IA para Desk Manager

3 agentes (Python + HTML) que implementam o fluxo **IAgentics + Desk Manager — Compras Corporativas sem e-PROC**,
mais um **Painel Central** que reúne os 3 em uma única tela.
Cada painel exibe as tabelas do Desk Manager automaticamente (sem etapa manual de "carregar dados") —
o usuário só aciona o botão de cálculo/decisão da IA.

O **Painel Central** roda tudo num processo Flask só — os 3 agentes são Blueprints montados sob
`/agente1`, `/agente2`, `/agente3` — então o deploy é de um serviço web único (ideal para Railway
ou qualquer PaaS). Localmente também dá pra rodar cada agente sozinho (`python -m agenteN....app`)
para testar isolado.

| Agente | Fase do fluxo | Path (montado pelo Painel Central) | O que faz |
|---|---|---|---|
| `painel_central` | — Tela única | `/` | Reúne os 3 agentes em abas (cada um na sua própria tela, sem stacking, iframe carregado sob demanda). |
| `agente1_classificador` | Fases 1+2 — Requisição Inteligente + Aprovação por Alçada | `/agente1/` | Valida a requisição, classifica categoria, avalia urgência (com ceticismo) e sugere fornecedores. Inválida → devolve ao solicitante. Válida → a IA já analisa a **alçada de aprovação** necessária (verifica o valor contra a tabela de alçadas, monta a cadeia de escalonamento Comprador → Gestor → Diretor → VP/Comitê e recomenda aprovar/reprovar) — decisão final é sempre humana (botões Aprovar/Reprovar no painel). Também sinaliza requisições elegíveis para **compra spot** (fast-track). Tem a aba **Configurações**, onde o usuário master edita a tabela de alçadas e as regras de compra spot — tudo persistido em `comum/config_regras.json`. |
| `agente2_cotacao` | Fase 3 — Cotação | `/agente2/` | Trabalha só com chamados já **Aprovados** pelo Agente 1. Libera **Gerar RFQ** e o **Mapa Comparativo IA** (Preço · Prazo · TCO · Score), registrando tudo como interação auditável no chamado. |
| `agente3_monitoramento` | Fase 4 — Fornecedores e Contratos | `/agente3/` | Score Automático (ranking por dados reais de SLA/qualidade/prazo), Spend Analysis & Relatórios, e decisão Renovar × Renegociar × Novo Sourcing (reinicia o ciclo). |

## Instalação

```bash
cd DM-Compras
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.exemplo .env         # e preencha as chaves
```

Variáveis no `.env`:
- `ANTHROPIC_API_KEY` — chave da API da Anthropic (Claude)
- `MODO_SIMULADO` — `true` usa as tabelas de exemplo em `comum/dados_simulados.py` em vez da API real do Desk Manager (ótimo para demonstração/teste)
- `DESK_API_URL`, `DESK_AUTH_KEY`, `DESK_PUBLIC_KEY` — credenciais da API real do Desk Manager (api.desk.ms). Sem elas (ou com `MODO_SIMULADO=true`), os agentes caem automaticamente no modo simulado.

## Execução — Painel Central (recomendado, tela única)

Um processo só, já com os 3 agentes montados:

```bash
python -m painel_central.app          # http://localhost:5000
```

No Windows, dá pra usar o atalho `iniciar_painel_central.bat` (duplo-clique) — ele abre o
Painel Central e já abre o navegador em `http://localhost:5000`. Cada agente tem sua própria
aba — só a aba selecionada é exibida, os painéis dos outros agentes não ficam empilhados na
tela. Não precisa "ligar" nada à parte: assim que o processo sobe, os 3 agentes já estão no ar.

## Execução manual (cada agente isolado, útil para depurar um agente sozinho)

```bash
python -m agente1_classificador.app   # http://localhost:5001
python -m agente2_cotacao.app         # http://localhost:5002
python -m agente3_monitoramento.app   # http://localhost:5003
```

## Deploy no Railway

O `Procfile` já está pronto (`gunicorn painel_central.app:app`) — é um serviço web único.

1. **Suba o repositório para o GitHub** (Railway faz deploy a partir de um repo Git):
   ```bash
   git init
   git add .
   git commit -m "DM-Compras"
   ```
   Crie um repositório vazio no GitHub e faça o push (`git remote add origin ...` / `git push -u origin main`).

2. **No Railway**: New Project → Deploy from GitHub repo → selecione este repositório. O Railway
   detecta o `Procfile` automaticamente (Nixpacks) e instala `requirements.txt`.

3. **Configure as variáveis de ambiente** do serviço (aba Variables no Railway):
   - `ANTHROPIC_API_KEY` — obrigatória, chave da API da Anthropic.
   - `MODO_SIMULADO=true` — para rodar com os dados de exemplo (recomendado para demo/POC, não
     precisa de credenciais do Desk Manager real).
   - Ou, para conectar ao Desk Manager real: `DESK_API_URL`, `DESK_AUTH_KEY`, `DESK_PUBLIC_KEY`
     (nesse caso pode omitir `MODO_SIMULADO`).
   - **Não configure `PORT`** — o Railway injeta essa variável automaticamente e o `Procfile` já
     usa `$PORT`.

4. Railway gera uma URL pública (`https://seu-app.up.railway.app`) — é o Painel Central, com os 3
   agentes já embutidos em `/agente1`, `/agente2`, `/agente3`.

**Limitação importante**: o "banco" simulado (`comum/estado_simulado.json`,
`comum/config_regras.json`) é um arquivo local ao container — funciona porque o Procfile roda
`--workers 1` (um processo só), mas ele **reseta a cada redeploy/restart** (filesystem efêmero do
Railway) e **não deve ser escalado para múltiplos workers/réplicas** sem trocar esse
armazenamento por um banco de verdade (Postgres/Redis, addons do próprio Railway) — do jeito que
está, múltiplos processos concorrentes voltariam a ter o mesmo problema de estado não
compartilhado que existia antes (cada worker com sua cópia). Para uma demo/POC single-instance,
isso é esperado e aceitável. Para uso real e contínuo com múltiplos usuários simultâneos, migre
`comum/dm_client_simulado.py` e `comum/config_store.py` para um banco compartilhado antes de
escalar.

Alternativa sem GitHub: [Railway CLI](https://docs.railway.app/guides/cli) — `railway login` e
depois `railway up` na raiz do projeto faz o deploy direto desta pasta.

## Uso dentro do Desk Manager

Cada agente serve seu painel HTML na raiz (`/`). Para embutir no Desk Manager, use um widget/iframe apontando para a URL do agente publicado:

```html
<iframe src="https://seu-servidor:5001/" style="width:100%;height:800px;border:none"></iframe>
```

As tabelas do painel são lidas diretamente do Desk Manager (real ou simulado) — não há campos de entrada manual para os dados que já existem lá. Interação, mudança de status e roteamento são gravados via API do Desk Manager (`/ChamadosSuporte/interagir`, `/ChamadosSuporte/alterar`).

## Arquitetura

```
comum/
  dm_client.py            # cliente real da API Desk Manager (autenticar, interagir, rotear, listar_*)
  dm_client_simulado.py   # mesma interface, persistida em comum/estado_simulado.json (JSON DB)
  fabrica_dm.py           # escolhe automaticamente cliente real ou simulado
  dados_simulados.py      # seed inicial: ChamadosSuporte, Fornecedores, Alçadas, OcorrenciasFornecedor,
                           # PedidosCompra, GestaoContratos, PropostasCotacao
  config_store.py         # lê/grava comum/config_regras.json (JSON DB das regras de negócio)
  config_regras.json      # gerado no primeiro uso — alçadas, compra spot
  estado_simulado.json    # gerado no primeiro uso — estado dos chamados simulados (ChamadosSuporte)
  claude_utils.py         # chamada ao Claude (claude-opus-4-8) com saída JSON estruturada
  estilo_painel.css       # CSS compartilhado dos painéis (servido em /estilo.css)
painel_central/
  app.py                  # app Flask principal: monta os 3 Blueprints + serve o painel central em /
  painel.html              # tela única com abas (uma por agente, iframe carregado sob demanda)
agenteN_.../
  app.py                   # Blueprint Flask do agente (rotas relativas: api/..., estilo.css)
                            # também roda standalone via `python -m agenteN_.../app`
  painel.html              # painel do agente (paths relativos — funciona standalone ou montado)
Procfile                   # comando de produção: gunicorn painel_central.app:app
```

- Modelo: `claude-opus-4-8` com adaptive thinking e **structured outputs** (`output_config.format` com JSON Schema) — resposta sempre em JSON válido.
- Os nomes de campos da API do Desk Manager (`Chave`, `TChamado`, status, endpoints de listagem) podem variar por conta — ajuste em `comum/dm_client.py`.
- A decisão de aprovação por alçada (Agente 1) é sempre humana: a IA analisa e recomenda, mas quem aprova/reprova de fato é o usuário no painel.

## Regras de negócio configuráveis (JSON DB)

`comum/config_regras.json` é a base de configuração editável pelo usuário master, na aba
**Configurações** do Agente 1 (`GET`/`POST /api/config`, via `comum/config_store.py`). Estrutura:

```json
{
  "alcadas": [ { "nivel": 1, "perfil": "Comprador", "limite": 30000.00, "sem_limite": false }, "..." ],
  "compra_spot": { "ativo": true, "limite_valor": 5000.00, "urgencia_minima": "alta", "categorias_permitidas": ["..."] }
}
```

- **Alçadas**: tabela de níveis de aprovação por valor (Comprador → Gestor da Área → Diretor →
  VP/Comitê) usada pelo Agente 1 logo após classificar a requisição — editar aqui muda a análise
  de alçada na hora, sem precisar mexer em código.
- **Compra spot**: marca a requisição como elegível para fast-track quando valor, urgência e
  categoria atendem aos critérios configurados (não pula etapas sozinha — é um sinalizador para o
  comprador decidir).

## Endpoints

Prefixo de cada agente quando montado pelo Painel Central: `/agente1`, `/agente2`, `/agente3`
(quando rodando standalone, é a raiz `/`).

| Agente | Endpoint | Descrição |
|---|---|---|
| central | `GET /api/agentes` | Lista os 3 agentes (id, nome, prefixo) — usado para montar as abas |
| 1 | `GET /api/tabela/chamados` | Chamados abertos (tabela ChamadosSuporte) |
| 1 | `POST /api/classificar` | `{chamado_chave}` — classifica, devolve se inválida, ou já analisa a alçada se válida |
| 1 | `POST /api/classificar/lote` | `{chamado_chaves?}` — classifica em lote (vazio = todos abertos) |
| 1 | `POST /api/aprovacao/decidir` | `{chamado_chave, decisao, decisor, justificativa}` — decisão humana de aprovação por alçada |
| 1 | `GET /api/categorias` | Lista de categorias usadas na classificação |
| 1 | `GET`/`POST /api/config` | Lê/grava `comum/config_regras.json` (alçadas, compra spot) |
| 2 | `GET /api/tabela/chamados` | Chamados com status Aprovado (vindos do Agente 1) |
| 2 | `GET /api/tabela/propostas?chamado_chave=` | Propostas recebidas (tabela PropostasCotacao) |
| 2 | `POST /api/rfq/gerar` | `{chamado_chave}` — gera RFQ (exige status Aprovado) |
| 2 | `POST /api/rfq/comparar` | `{chamado_chave}` — Mapa Comparativo IA (exige status Aprovado) |
| 2 | `POST /api/pedido/registrar` | `{chamado_chave, fornecedor, valor, comprador, justificativa}` |
| 3 | `GET /api/tabela/ocorrencias` | Tabela OcorrenciasFornecedor |
| 3 | `POST /api/score` | Calcula Score Automático / ranking |
| 3 | `GET /api/tabela/pedidos` | Tabela PedidosCompra |
| 3 | `POST /api/spend-analysis` | Gera Spend Analysis do período |
| 3 | `GET /api/tabela/contratos` | Tabela GestaoContratos |
| 3 | `POST /api/renovacao` | `{chamado_chave}` — decide renovar/renegociar/novo sourcing |
