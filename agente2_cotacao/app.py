"""AGENTE 2 — Cotação Automatizada (RFQ) + Mapa Comparativo IA (Fase 3 do fluxo).

A aprovação por alçada acontece no Agente 1 (Fase 1+2 combinadas). Este agente
só trabalha com chamados que já saíram de lá com status "Aprovado":

  POST /api/rfq/gerar     -> gera RFQ (só para chamados já Aprovados)
  POST /api/rfq/comparar  -> Mapa Comparativo IA (Preço · Prazo · TCO · Score)
                              usando as propostas já recebidas (tabela
                              PropostasCotacao) e registra tudo no chamado

Executar da raiz do projeto:  python -m agente2_cotacao.app
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Blueprint, jsonify, request, send_file
from flask_cors import CORS

load_dotenv()

from comum.claude_utils import chamar_claude_json
from comum.fabrica_dm import obter_cliente_dm
from comum.config_store import carregar_config

bp = Blueprint("agente2", __name__)

dm, DM_SIMULADO = obter_cliente_dm()

# ------------------------------------------------------------------ schemas
SCHEMA_RFQ = {
    "type": "object",
    "properties": {
        "assunto_email": {"type": "string"},
        "corpo_email": {
            "type": "string",
            "description": "E-mail de RFQ pronto para envio, com placeholders {NOME_FORNECEDOR}",
        },
        "itens_cotacao": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "item": {"type": "string"},
                    "quantidade": {"type": "string"},
                    "especificacao": {"type": "string"},
                },
                "required": ["item", "quantidade", "especificacao"],
                "additionalProperties": False,
            },
        },
        "prazo_resposta_sugerido": {"type": "string"},
        "criterios_avaliacao": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["assunto_email", "corpo_email", "itens_cotacao",
                 "prazo_resposta_sugerido", "criterios_avaliacao"],
    "additionalProperties": False,
}

SCHEMA_MAPA = {
    "type": "object",
    "properties": {
        "propostas_padronizadas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "fornecedor": {"type": "string"},
                    "preco_total": {"type": "number"},
                    "prazo_entrega_dias": {"type": "integer"},
                    "condicao_pagamento": {"type": "string"},
                    "tco_estimado": {"type": "number"},
                    "score": {"type": "number", "description": "0 a 100"},
                    "pontos_fortes": {"type": "array", "items": {"type": "string"}},
                    "pontos_fracos": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["fornecedor", "preco_total", "prazo_entrega_dias",
                             "condicao_pagamento", "tco_estimado", "score",
                             "pontos_fortes", "pontos_fracos"],
                "additionalProperties": False,
            },
        },
        "fornecedor_recomendado": {"type": "string"},
        "justificativa_recomendacao": {"type": "string"},
        "alertas": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Riscos, inconsistências ou propostas fora do padrão",
        },
    },
    "required": ["propostas_padronizadas", "fornecedor_recomendado",
                 "justificativa_recomendacao", "alertas"],
    "additionalProperties": False,
}

# ------------------------------------------------------------------ prompts
SYSTEM_RFQ = """Você é o Agente de Cotação (RFQ) da integração IAgentics + Desk Manager.
Gere uma RFQ profissional em português para envio a fornecedores homologados:

- assunto_email: direto, com número/objeto da compra.
- corpo_email: cabeçalho, contexto da necessidade, itens detalhados, prazo de
  resposta, forma de envio da proposta e dados de contato do comprador (use
  placeholder {NOME_COMPRADOR} e {NOME_FORNECEDOR}).
- itens_cotacao: um item por linha, com especificação completa o suficiente
  para o fornecedor precificar sem retrabalho.
- criterios_avaliacao: liste os critérios que serão usados no Mapa Comparativo
  (preço, prazo, TCO, condições de pagamento, garantia) para que o fornecedor
  já saiba como será avaliado.

Não invente especificações não informadas na requisição — marque como
'a confirmar com o solicitante' quando faltar dado técnico."""

SYSTEM_MAPA = """Você é o Agente de Mapa Comparativo IA da integração IAgentics + Desk Manager.
Receba propostas de fornecedores (texto livre, formatos variados) e:

1. PADRONIZE cada proposta: preço total (some itens se vier por unidade),
   prazo em dias corridos/úteis conforme informado, condição de pagamento.
2. Estime o TCO (Total Cost of Ownership) somando ao preço: frete não incluso,
   custos de instalação/configuração não inclusos, garantia mais curta que a
   concorrência (custo de risco), suporte pago à parte. Se a proposta já inclui
   tudo, TCO = preço total.
3. Calcule um SCORE de 0 a 100 ponderando: preço (35%, menor preço relativo
   pontua mais), prazo (20%, menor prazo pontua mais), TCO (25%, menor TCO
   pontua mais), condições e riscos (20%: garantia, pagamento, suporte,
   histórico do fornecedor se mencionado).
4. RECOMENDE o fornecedor vencedor com justificativa objetiva, citando os
   números que embasam a escolha (não só "melhor custo-benefício" vago).
5. Sinalize ALERTAS: valores inconsistentes com o mercado, prazos irreais,
   ausência de informação de garantia/pagamento, propostas divergentes da
   especificação pedida.

Não invente valores ausentes na proposta — use alertas para apontar a lacuna
em vez de estimar sem base."""


@bp.route("/")
def painel():
    return send_file(Path(__file__).parent / "painel.html")


@bp.route("/estilo.css")
def estilo():
    return send_file(Path(__file__).parent.parent / "comum" / "estilo_painel.css", mimetype="text/css")


# ---------------------------------------------------------- tabelas (leitura)
@bp.route("/api/tabela/chamados", methods=["GET"])
def tabela_chamados():
    """Requisições Aprovadas na Fase 1+2 pelo Agente 1 (tabela ChamadosSuporte)."""
    return jsonify({"linhas": dm.listar_chamados()})


@bp.route("/api/tabela/propostas", methods=["GET"])
def tabela_propostas():
    """Propostas já recebidas dos fornecedores (tabela PropostasCotacao),
    filtradas por chamado."""
    chave = request.args.get("chamado_chave")
    return jsonify({"linhas": dm.listar_propostas_cotacao(chave)})


# --------------------------------------------------------------- cotação (RFQ)
@bp.route("/api/rfq/gerar", methods=["POST"])
def gerar_rfq():
    d = request.get_json(force=True)
    chave = d.get("chamado_chave")
    chamado = next((c for c in dm.listar_chamados() if c["chave"] == chave), None)
    if not chamado:
        return jsonify({"erro": f"Chamado {chave} não encontrado na tabela ChamadosSuporte"}), 404
    if chamado.get("status") != "Aprovado":
        return jsonify({"erro": f"Chamado {chave} ainda não foi Aprovado (status atual: {chamado.get('status')}). "
                                 f"Conclua a Aprovação por Alçada no Agente 1 antes de gerar a RFQ."}), 409

    criterios_rfq = carregar_config().get("criterios_rfq") or []
    criterios_txt = "\n".join(f"- {c}" for c in criterios_rfq) or "(nenhum critério padrão cadastrado)"

    prompt = f"""Requisição aprovada (tabela ChamadosSuporte do Desk Manager) — gerar RFQ:

Item/objeto da compra: {chamado.get('item', '')}
Quantidade: {chamado.get('quantidade', '')}
Descrição/justificativa: {chamado.get('descricao', '')}
Centro de custo: {chamado.get('centro_custo', '')}
Urgência: {chamado.get('urgencia', '')}

Critérios de avaliação padrão da empresa (cadastrados na tela de Configurações
do Agente 1 — use estes como base de criterios_avaliacao, pode complementar
com critérios específicos desta requisição se fizer sentido):
{criterios_txt}"""

    rfq = chamar_claude_json(SYSTEM_RFQ, prompt, SCHEMA_RFQ)
    return jsonify({"chamado": chamado, "rfq": rfq})


@bp.route("/api/rfq/comparar", methods=["POST"])
def comparar():
    d = request.get_json(force=True)
    chave = d.get("chamado_chave")
    chamado = next((c for c in dm.listar_chamados() if c["chave"] == chave), None)
    if not chamado:
        return jsonify({"erro": f"Chamado {chave} não encontrado na tabela ChamadosSuporte"}), 404
    if chamado.get("status") != "Aprovado":
        return jsonify({"erro": f"Chamado {chave} ainda não foi Aprovado (status atual: {chamado.get('status')})."}), 409

    propostas = dm.listar_propostas_cotacao(chave)
    if not propostas:
        return jsonify({"erro": f"Nenhuma proposta encontrada para o chamado {chave} na tabela PropostasCotacao"}), 404

    blocos = "\n\n".join(
        f"--- PROPOSTA — Fornecedor: {p.get('fornecedor', '?')} ---\n{p.get('texto', '')}"
        for p in propostas
    )
    prompt = f"""Objeto da cotação: {chamado.get('item', '')}
Quantidade: {chamado.get('quantidade', '')}

Propostas coletadas dos fornecedores (tabela PropostasCotacao do Desk Manager):

{blocos}

Monte o Mapa Comparativo IA e recomende o fornecedor."""

    mapa = chamar_claude_json(SYSTEM_MAPA, prompt, SCHEMA_MAPA)

    # Registro auditável no chamado do Desk Manager
    acao_dm = None
    try:
        linhas = [
            f"- {p['fornecedor']}: R$ {p['preco_total']:.2f} | "
            f"{p['prazo_entrega_dias']}d | TCO R$ {p['tco_estimado']:.2f} | "
            f"Score {p['score']:.0f}"
            for p in mapa["propostas_padronizadas"]
        ]
        dm.interagir_chamado(
            chave,
            "[Agente IA] Mapa Comparativo de Cotação\n"
            + "\n".join(linhas)
            + f"\n\nRecomendado: {mapa['fornecedor_recomendado']}\n"
            + f"Justificativa: {mapa['justificativa_recomendacao']}",
        )
        acao_dm = "mapa_registrado_no_chamado"
    except Exception as e:
        acao_dm = f"erro_desk_manager: {e}"

    return jsonify({"chamado": chamado, "propostas": propostas, "mapa": mapa, "acao_desk_manager": acao_dm})


@bp.route("/api/pedido/registrar", methods=["POST"])
def registrar_pedido():
    """Comprador seleciona fornecedor -> gera registro auditável do pedido no DM."""
    d = request.get_json(force=True)
    chave = d.get("chamado_chave")
    if not chave:
        return jsonify({"erro": "chamado_chave obrigatório"}), 400
    try:
        dm.interagir_chamado(
            chave,
            "[Agente IA] Pedido de compra gerado\n"
            f"Fornecedor selecionado: {d.get('fornecedor', '')}\n"
            f"Valor: {d.get('valor', '')}\n"
            f"Decisão registrada por: {d.get('comprador', '')}\n"
            f"Justificativa: {d.get('justificativa', '')}",
            status="Pedido Gerado",
        )
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"erro": str(e)}), 502


if __name__ == "__main__":
    from flask import Flask
    from comum.erros import registrar_handler_erro_json
    app = Flask(__name__)
    CORS(app)
    registrar_handler_erro_json(app)
    app.register_blueprint(bp)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORTA_AGENTE2", 5002)), debug=True)
