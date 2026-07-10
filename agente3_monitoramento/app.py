"""AGENTE 3 — Monitoramento IA de Fornecedores + Score Automático (Fase 3 do fluxo).

As tabelas (ocorrências de fornecedor, pedidos de compra, contratos) vêm
diretamente do Desk Manager via dm.listar_*() — o painel apenas exibe o que
já existe lá. O usuário só aciona o botão de cálculo (Score, Spend Analysis
ou Análise de Renovação); os dados de entrada não são digitados manualmente.

  1. GET  /api/tabela/ocorrencias -> tabela de desempenho por fornecedor
     POST /api/score              -> calcula o Score Automático / ranking
  2. GET  /api/tabela/pedidos     -> tabela de pedidos de compra do período
     POST /api/spend-analysis     -> gera o Spend Analysis
  3. GET  /api/tabela/contratos   -> tabela de contratos (Gestão de Contratos)
     POST /api/renovacao          -> decide Renovar / Renegociar / Novo Sourcing
                                      para um contrato da tabela (por chamado_chave)

Executar da raiz do projeto:  python -m agente3_monitoramento.app
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Blueprint, jsonify, request, send_file
from flask_cors import CORS

load_dotenv()

from comum.claude_utils import chamar_claude_json
from comum.fabrica_dm import obter_cliente_dm

bp = Blueprint("agente3", __name__)

dm, DM_SIMULADO = obter_cliente_dm()

SCHEMA_SCORE = {
    "type": "object",
    "properties": {
        "ranking": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "fornecedor": {"type": "string"},
                    "score_geral": {"type": "number", "description": "0 a 100"},
                    "score_sla_entrega": {"type": "number"},
                    "score_qualidade": {"type": "number"},
                    "score_prazo": {"type": "number"},
                    "tendencia": {"type": "string", "enum": ["melhorando", "estavel", "piorando"]},
                    "classificacao": {"type": "string", "enum": ["preferencial", "aprovado", "em_observacao", "critico"]},
                    "principais_ocorrencias": {"type": "array", "items": {"type": "string"}},
                    "acao_recomendada": {"type": "string"},
                },
                "required": ["fornecedor", "score_geral", "score_sla_entrega",
                             "score_qualidade", "score_prazo", "tendencia",
                             "classificacao", "principais_ocorrencias", "acao_recomendada"],
                "additionalProperties": False,
            },
        },
        "resumo_executivo": {"type": "string"},
    },
    "required": ["ranking", "resumo_executivo"],
    "additionalProperties": False,
}

SCHEMA_SPEND = {
    "type": "object",
    "properties": {
        "gasto_total_periodo": {"type": "number"},
        "por_categoria": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "categoria": {"type": "string"},
                    "valor": {"type": "number"},
                    "percentual": {"type": "number"},
                },
                "required": ["categoria", "valor", "percentual"],
                "additionalProperties": False,
            },
        },
        "top_fornecedores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "fornecedor": {"type": "string"},
                    "valor": {"type": "number"},
                },
                "required": ["fornecedor", "valor"],
                "additionalProperties": False,
            },
        },
        "oportunidades_economia": {"type": "array", "items": {"type": "string"}},
        "riscos_identificados": {"type": "array", "items": {"type": "string"}},
        "relatorio_executivo": {"type": "string"},
    },
    "required": ["gasto_total_periodo", "por_categoria", "top_fornecedores",
                 "oportunidades_economia", "riscos_identificados", "relatorio_executivo"],
    "additionalProperties": False,
}

SCHEMA_RENOVACAO = {
    "type": "object",
    "properties": {
        "decisao": {"type": "string", "enum": ["renovar", "renegociar", "novo_sourcing"]},
        "justificativa": {"type": "string"},
        "pontos_renegociacao": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Cláusulas/condições a renegociar, se aplicável",
        },
        "riscos_da_troca": {"type": "array", "items": {"type": "string"}},
        "prazo_recomendado_para_acao": {"type": "string"},
    },
    "required": ["decisao", "justificativa", "pontos_renegociacao",
                 "riscos_da_troca", "prazo_recomendado_para_acao"],
    "additionalProperties": False,
}

SYSTEM_SCORE = """Você é o Agente de Monitoramento IA Contínuo de fornecedores
(IAgentics + Desk Manager). Calcule o Score Automático de cada fornecedor a partir
dos dados reais informados (entregas, SLA, qualidade, prazo, ocorrências).

CÁLCULO (aplique de forma consistente e auditável, mostre o raciocínio nos
principais_ocorrencias, não apenas o número final):
- score_sla_entrega = (entregas no prazo / total de entregas) × 100, ajustado
  para baixo se o atraso máximo for muito longo mesmo com poucas ocorrências
  (um atraso de 10+ dias pesa mais que vários atrasos de 1-2 dias).
- score_qualidade = 100 menos uma penalidade proporcional a ocorrências de
  qualidade por volume de entregas (ocorrências raras em alto volume pesam
  menos que as mesmas ocorrências em baixo volume).
- score_prazo = correlacionado ao SLA de entrega, mas pondere o NPS interno
  como sinal de percepção do time (nem sempre bate 1:1 com os números frios).
- score_geral = média ponderada: SLA entrega 40%, qualidade 35%, prazo 25%.
- classificação por score_geral: preferencial (>=85), aprovado (70-84),
  em_observacao (50-69), critico (<50).
- tendencia: "melhorando"/"piorando" apenas se houver sinal explícito nos
  dados (ex.: observações mencionando histórico); caso contrário "estavel".

CALIBRAGEM DE EXEMPLO: fornecedor com 12 entregas e 100% no prazo mas volume
baixo deve ser marcado como preferencial, porém a acao_recomendada deve
mencionar a amostra pequena e sugerir ampliar gradualmente o volume antes de
tratá-lo como fornecedor estratégico — não ignore o tamanho da amostra.

Não invente dados que não estão na tabela. Se faltar informação para um
fornecedor, reflita isso na ação recomendada em vez de estimar sem base."""

SYSTEM_SPEND = """Você é o Agente de Spend Analysis (IAgentics + Desk Manager).
A partir dos pedidos de compra do período, produza:
- gasto_total_periodo: soma exata de todos os pedidos.
- por_categoria: agrupe por categoria, some os valores, calcule o percentual
  sobre o total (os percentuais devem somar ~100, arredondamento tolerável).
- top_fornecedores: ordene por valor total gasto, do maior para o menor.
- oportunidades_economia: concretas e acionáveis (ex.: "consolidar os 3
  pedidos de TI com o fornecedor X em um contrato anual para negociar desconto
  por volume"), nunca genéricas como "negociar melhores preços".
- riscos_identificados: concentração de gasto em um único fornecedor por
  categoria (>50% do gasto da categoria em um fornecedor é risco), contratos
  que aparecem repetidamente sem alternativa homologada.
Seja objetivo e baseado apenas nos dados fornecidos — não estime valores que
não estão na tabela de pedidos."""

SYSTEM_RENOVACAO = """Você é o Agente de Gestão de Contratos (IAgentics + Desk Manager).
Decida sobre o contrato prestes a vencer, cruzando desempenho real do
fornecedor com as condições contratuais e o mercado:

- RENOVAR: fornecedor com bom score (SLA e qualidade consistentes) E condições
  contratuais já competitivas frente ao mercado atual.
- RENEGOCIAR: fornecedor com bom desempenho, mas condições desatualizadas
  (preço acima de mercado, SLA de atendimento frouxo, multas irrisórias,
  sem reajuste correspondente à inflação/mercado há muito tempo). Liste em
  pontos_renegociacao as cláusulas específicas a mudar, não genéricas.
- NOVO_SOURCING: score baixo, SLA de entrega abaixo da meta contratual,
  ocorrências graves recorrentes, OU existe alternativa já homologada no
  mercado com desempenho claramente superior disponível para a mesma região/
  escopo — dispara novo ciclo de compra (a Fase 3 do fluxo volta ao início,
  Fase 1, para abrir nova requisição de sourcing).

Critério de desempate: quando o fornecedor tem bom relacionamento mas SLA
abaixo da meta contratual (ex.: meta 95%, real 67%) e já existe concorrente
homologado superior, prefira NOVO_SOURCING a RENEGOCIAR — renegociar um
fornecedor cronicamente abaixo da meta raramente resolve o problema estrutural.

Justifique citando os números (SLA real vs. meta, prazo desde o último
reajuste, diferença de SLA para o concorrente) — não use adjetivos vagos."""


@bp.route("/")
def painel():
    return send_file(Path(__file__).parent / "painel.html")


@bp.route("/estilo.css")
def estilo():
    return send_file(Path(__file__).parent.parent / "comum" / "estilo_painel.css", mimetype="text/css")


# ---------------------------------------------------------- tabelas (leitura)
@bp.route("/api/tabela/ocorrencias", methods=["GET"])
def tabela_ocorrencias():
    return jsonify({"linhas": dm.listar_ocorrencias_fornecedor()})


@bp.route("/api/tabela/pedidos", methods=["GET"])
def tabela_pedidos():
    return jsonify({"linhas": dm.listar_pedidos_compra()})


@bp.route("/api/tabela/contratos", methods=["GET"])
def tabela_contratos():
    return jsonify({"linhas": dm.listar_contratos()})


# --------------------------------------------------------------- cálculos IA
def _texto_ocorrencias(linhas: list) -> str:
    return "\n".join(
        f"- {o['fornecedor']}: {o['entregas']} entregas, {o['no_prazo']} no prazo "
        f"({o['no_prazo'] / o['entregas'] * 100:.0f}%), atraso máx. {o['atrasos_dias_max']}d, "
        f"{o['ocorrencias_qualidade']} ocorrências de qualidade, NPS interno {o['nps_interno']}. "
        f"{o.get('observacoes', '')}"
        for o in linhas
    )


@bp.route("/api/score", methods=["POST"])
def score():
    linhas = dm.listar_ocorrencias_fornecedor()
    prompt = f"""Dados de desempenho dos fornecedores (origem: Desk Manager —
tabela OcorrenciasFornecedor, atualizada em tempo real):

{_texto_ocorrencias(linhas)}

Calcule o Score Automático e o ranking para todos os fornecedores listados."""
    resultado = chamar_claude_json(SYSTEM_SCORE, prompt, SCHEMA_SCORE)
    return jsonify(resultado)


def _texto_pedidos(linhas: list) -> str:
    return "\n".join(
        f"Pedido {p['pedido']} | {p['data']} | {p['categoria']} | {p['fornecedor']} | "
        f"R$ {p['valor']:.2f}"
        for p in linhas
    )


@bp.route("/api/spend-analysis", methods=["POST"])
def spend():
    linhas = dm.listar_pedidos_compra()
    prompt = f"""Pedidos de compra do período (origem: Desk Manager — tabela
PedidosCompra, atualizada em tempo real):

{_texto_pedidos(linhas)}

Gere o Spend Analysis completo a partir destes pedidos."""
    resultado = chamar_claude_json(SYSTEM_SPEND, prompt, SCHEMA_SPEND)
    return jsonify(resultado)


@bp.route("/api/renovacao", methods=["POST"])
def renovacao():
    d = request.get_json(force=True)
    chave = d.get("chamado_chave")
    contrato = next(
        (c for c in dm.listar_contratos() if c.get("chamado_chave") == chave),
        None,
    )
    if not contrato:
        return jsonify({"erro": f"Contrato do chamado {chave} não encontrado na tabela GestaoContratos"}), 404

    prompt = f"""Contrato próximo do vencimento (origem: Desk Manager — tabela
GestaoContratos):

Fornecedor: {contrato.get('fornecedor', '')}
Objeto do contrato: {contrato.get('objeto', '')}
Vencimento: {contrato.get('vencimento', '')}
Valor anual: R$ {contrato.get('valor_anual', 0):.2f}
Desempenho do fornecedor (score, ocorrências, SLA): {contrato.get('desempenho', '')}
Condições atuais do contrato: {contrato.get('condicoes', '')}
Contexto de mercado conhecido: {contrato.get('mercado', '')}

Decida: renovar, renegociar ou novo sourcing?"""
    resultado = chamar_claude_json(SYSTEM_RENOVACAO, prompt, SCHEMA_RENOVACAO)

    # Se decisão = novo_sourcing, registra no DM para reiniciar o ciclo
    acao_dm = None
    if chave:
        try:
            dm.interagir_chamado(
                chave,
                "[Agente IA] Análise de renovação de contrato\n"
                f"Fornecedor: {contrato.get('fornecedor', '')}\n"
                f"Decisão: {resultado['decisao'].upper()}\n"
                f"Justificativa: {resultado['justificativa']}",
                status="Novo Sourcing" if resultado["decisao"] == "novo_sourcing" else "",
            )
            acao_dm = "registrado_no_chamado"
        except Exception as e:
            acao_dm = f"erro_desk_manager: {e}"

    return jsonify({"contrato": contrato, "analise": resultado, "acao_desk_manager": acao_dm})


if __name__ == "__main__":
    from flask import Flask
    from comum.erros import registrar_handler_erro_json
    app = Flask(__name__)
    CORS(app)
    registrar_handler_erro_json(app)
    app.register_blueprint(bp)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORTA_AGENTE3", 5003)), debug=True)
