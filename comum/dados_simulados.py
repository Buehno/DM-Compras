"""Dados simulados das tabelas do Desk Manager (estruturados, prontos para
exibição direta em tabela HTML — sem etapa manual de "carregar exemplo").

Representa o que normalmente viria das tabelas reais do DM:
  - ChamadosSuporte       (requisições de compra abertas no portal)
  - CadastroFornecedor    (fornecedores homologados)
  - GestaoContratos       (contratos vigentes/vencendo)
  - PedidosCompra         (histórico de pedidos, para Spend Analysis)
  - OcorrenciasFornecedor (registros de entrega/qualidade usados no Score)
  - PropostasCotacao      (propostas recebidas de fornecedores em RFQ abertas)

Usado por comum/dm_client_simulado.py quando MODO_SIMULADO=true no .env
(sem precisar de credenciais reais da API do Desk Manager).
"""

CHAMADOS = [
    {
        "chave": "000451",
        "solicitante": "Marcos Vidal (Engenharia)",
        "centro_custo": "CC-3102 Engenharia de Produto",
        "item": "Notebook Dell Latitude 5440 i7 16GB",
        "quantidade": "8",
        "urgencia": "alta",
        "valor_estimado": 65000.00,
        "descricao": "Renovação de parque de máquinas do time de engenharia, "
                      "notebooks atuais com mais de 5 anos apresentando falhas recorrentes.",
        "status": "Aberto",
    },
    {
        "chave": "000452",
        "solicitante": "Fernanda Lopes (Marketing)",
        "centro_custo": "CC-2200 Marketing",
        "item": "coisas para o evento",
        "quantidade": "",
        "urgencia": "critica",
        "valor_estimado": 18000.00,
        "descricao": "precisamos comprar material para o evento de outubro",
        "status": "Aberto",
    },
    {
        "chave": "000453",
        "solicitante": "Rafael Nogueira (Facilities)",
        "centro_custo": "CC-1000 Facilities",
        "item": "Serviço de manutenção preventiva de ar-condicionado (contrato anual)",
        "quantidade": "1",
        "urgencia": "media",
        "valor_estimado": 62400.00,
        "descricao": "Renovação do contrato de manutenção do sistema de climatização "
                      "da matriz, 42 unidades split e 2 centrais.",
        "status": "Aberto",
    },
    {
        "chave": "000454",
        "solicitante": "Camila Duarte (Diretoria Comercial)",
        "centro_custo": "CC-1500 Diretoria Comercial",
        "item": "Licenciamento anual de CRM corporativo (350 usuários)",
        "quantidade": "350",
        "urgencia": "alta",
        "valor_estimado": 420000.00,
        "descricao": "Renovação do contrato de CRM para o próximo ciclo anual, incluindo módulo "
                      "de automação de vendas e suporte premium.",
        "status": "Aberto",
    },
]

# Alçadas de aprovação por valor (workflow multi-nível da Fase 2).
# "limite": null (sem_limite=true) representa o teto final, sem valor máximo.
ALCADAS = [
    {"nivel": 1, "perfil": "Comprador", "limite": 30000.00, "sem_limite": False},
    {"nivel": 2, "perfil": "Gestor da Área", "limite": 100000.00, "sem_limite": False},
    {"nivel": 3, "perfil": "Diretor", "limite": 300000.00, "sem_limite": False},
    {"nivel": 4, "perfil": "VP / Comitê de Compras", "limite": None, "sem_limite": True},
]

FORNECEDORES = [
    {"nome": "TechSupply Distribuidora", "categoria": "TI e Tecnologia", "cnpj": "12.345.678/0001-90", "homologado": True},
    {"nome": "InfoWay Equipamentos", "categoria": "TI e Tecnologia", "cnpj": "23.456.789/0001-11", "homologado": True},
    {"nome": "NordesteTech Corporativa", "categoria": "TI e Tecnologia", "cnpj": "34.567.890/0001-22", "homologado": True},
    {"nome": "ClimaTotal Manutenção", "categoria": "Manutenção e Facilities", "cnpj": "45.678.901/0001-33", "homologado": True},
    {"nome": "Refrigera Serviços Técnicos", "categoria": "Manutenção e Facilities", "cnpj": "56.789.012/0001-44", "homologado": True},
]

# Ocorrências/entregas por fornecedor (tabela usada pelo Agente 3 no Score Automático)
OCORRENCIAS_FORNECEDOR = [
    {"fornecedor": "TechSupply Distribuidora", "entregas": 52, "no_prazo": 49, "atrasos_dias_max": 4,
     "ocorrencias_qualidade": 2, "nps_interno": 8.7,
     "observacoes": "3 atrasos de 2-4 dias; peças com defeito trocadas em garantia."},
    {"fornecedor": "InfoWay Equipamentos", "entregas": 31, "no_prazo": 21, "atrasos_dias_max": 12,
     "ocorrencias_qualidade": 5, "nps_interno": 5.2,
     "observacoes": "10 atrasos (4 acima de 10 dias); produtos divergentes da especificação; "
                     "2 chamados de suporte não respondidos dentro do SLA."},
    {"fornecedor": "NordesteTech Corporativa", "entregas": 12, "no_prazo": 12, "atrasos_dias_max": 0,
     "ocorrencias_qualidade": 0, "nps_interno": 9.4,
     "observacoes": "Fornecedor novo, ainda com volume baixo de pedidos."},
    {"fornecedor": "ClimaTotal Manutenção", "entregas": 18, "no_prazo": 17, "atrasos_dias_max": 1,
     "ocorrencias_qualidade": 1, "nps_interno": 8.9,
     "observacoes": "1 ocorrência de retrabalho em visita técnica."},
    {"fornecedor": "Refrigera Serviços Técnicos", "entregas": 9, "no_prazo": 6, "atrasos_dias_max": 5,
     "ocorrencias_qualidade": 2, "nps_interno": 4.5,
     "observacoes": "3 atrasos superiores a 5 dias; 2 reclamações de qualidade do serviço."},
]

# Pedidos de compra do período — tabela usada pelo Agente 3 no Spend Analysis
PEDIDOS_COMPRA = [
    {"pedido": "000198", "data": "2026-01-14", "categoria": "TI e Tecnologia", "fornecedor": "TechSupply Distribuidora", "valor": 89400.00},
    {"pedido": "000201", "data": "2026-01-22", "categoria": "TI e Tecnologia", "fornecedor": "InfoWay Equipamentos", "valor": 42150.00},
    {"pedido": "000207", "data": "2026-02-03", "categoria": "Manutenção e Facilities", "fornecedor": "ClimaTotal Manutenção", "valor": 28600.00},
    {"pedido": "000212", "data": "2026-02-18", "categoria": "TI e Tecnologia", "fornecedor": "TechSupply Distribuidora", "valor": 61200.00},
    {"pedido": "000219", "data": "2026-03-05", "categoria": "Materiais de Escritório", "fornecedor": "Office Center Suprimentos", "valor": 9870.00},
    {"pedido": "000225", "data": "2026-03-21", "categoria": "Manutenção e Facilities", "fornecedor": "Refrigera Serviços Técnicos", "valor": 14300.00},
    {"pedido": "000231", "data": "2026-04-02", "categoria": "TI e Tecnologia", "fornecedor": "NordesteTech Corporativa", "valor": 33500.00},
    {"pedido": "000238", "data": "2026-04-19", "categoria": "Serviços Profissionais", "fornecedor": "Consultoria ProGestão", "valor": 75000.00},
    {"pedido": "000244", "data": "2026-05-06", "categoria": "TI e Tecnologia", "fornecedor": "TechSupply Distribuidora", "valor": 102300.00},
    {"pedido": "000250", "data": "2026-05-27", "categoria": "Manutenção e Facilities", "fornecedor": "ClimaTotal Manutenção", "valor": 31900.00},
    {"pedido": "000256", "data": "2026-06-10", "categoria": "Logística e Frete", "fornecedor": "TransLog Cargas", "valor": 18400.00},
    {"pedido": "000261", "data": "2026-06-28", "categoria": "TI e Tecnologia", "fornecedor": "InfoWay Equipamentos", "valor": 55700.00},
]

# Contratos em Gestão de Contratos — o de índice 0 está prestes a vencer
CONTRATOS = [
    {
        "chamado_chave": "000453",
        "fornecedor": "Refrigera Serviços Técnicos",
        "objeto": "Manutenção preventiva e corretiva de sistema de climatização (42 splits + 2 centrais)",
        "vencimento": "30/09/2026",
        "valor_anual": 62400.00,
        "desempenho": "Score geral 58/100 (em observação). SLA de entrega 67% (meta contratual: 95%). "
                      "3 atrasos superiores a 5 dias no último trimestre. 2 reclamações de qualidade do serviço.",
        "condicoes": "Contrato assinado há 3 anos, sem reajuste desde então. Multa de atraso irrisória (0,5% ao dia, "
                     "teto de 5%). SLA de atendimento de chamado emergencial: 48h (mercado pratica 12-24h hoje).",
        "mercado": "ClimaTotal Manutenção (concorrente já homologado) oferece SLA de 95% de entregas no prazo, "
                   "NPS interno 8.9/10, e cobre a mesma região com estrutura própria de plantão 24h.",
        "status": "Vencimento próximo",
    },
]

# Propostas recebidas em RFQ aberta (chamado 000451 — 8x notebook)
PROPOSTAS_COTACAO = [
    {
        "chamado_chave": "000451",
        "fornecedor": "TechSupply Distribuidora",
        "texto": "Proposta para 8x Notebook Dell Latitude 5440 i7 16GB 512GB SSD.\n"
                 "Valor unitário: R$ 8.200,00 | Total: R$ 65.600,00\n"
                 "Prazo de entrega: 12 dias úteis | Garantia: 3 anos on-site\n"
                 "Condição de pagamento: 30/60 dias | Frete incluso | Instalação e configuração inclusas.",
    },
    {
        "chamado_chave": "000451",
        "fornecedor": "InfoWay Equipamentos",
        "texto": "Cotação 8 unidades Notebook Dell Latitude 5440.\n"
                 "Valor unitário: R$ 7.850,00 | Total: R$ 62.800,00\n"
                 "Prazo de entrega: 25 dias úteis | Garantia: 1 ano balcão (upgrade para on-site +R$ 1.200 total)\n"
                 "Pagamento: à vista com 3% desconto ou 30 dias | Frete não incluso (aprox. R$ 900,00).",
    },
    {
        "chamado_chave": "000451",
        "fornecedor": "NordesteTech Corporativa",
        "texto": "Proposta comercial - 8 notebooks Dell Latitude 5440 i7/16GB.\n"
                 "Valor total: R$ 68.400,00 (unitário R$ 8.550,00)\n"
                 "Entrega: 10 dias úteis | Garantia estendida 3 anos on-site + seguro contra quebra acidental\n"
                 "Pagamento: 30/60/90 dias | Frete e instalação inclusos | Suporte técnico dedicado 12 meses.",
    },
]

CATEGORIAS_DASHBOARD = ["TI e Tecnologia", "Manutenção e Facilities", "Materiais de Escritório",
                         "Serviços Profissionais", "Logística e Frete"]
