"""AGENTE 1 — Classificador de Requisição + Aprovação por Alçada (Fases 1 e 2
do fluxo).

Recebe o chamado aberto no Portal DM (item, qtde, urgência, centro de custo),
classifica via IA (categoria, fornecedores sugeridos, roteamento), valida a
requisição e:
  - inválida  -> devolve ao solicitante (interação no chamado)
  - válida    -> analisa a alçada de aprovação necessária (Gestor -> Diretor ->
                 VP/Comitê, conforme a tabela de alçadas) e aguarda a decisão
                 humana (Aprovar/Reprovar) antes de liberar o chamado para
                 cotação (Agente 2).

A tabela de alçadas e as regras de compra spot ficam na aba Configurações
deste agente, editáveis pelo usuário master e persistidas em
comum/config_regras.json.

Executar da raiz do projeto:  python -m agente1_classificador.app
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Blueprint, jsonify, request, send_file
from flask_cors import CORS

load_dotenv()

from comum.claude_utils import chamar_claude_json
from comum.fabrica_dm import obter_cliente_dm
from comum.config_store import (
    carregar_config, salvar_config, elegivel_compra_spot, eh_admin, buscar_responsavel_time,
)

bp = Blueprint("agente1", __name__)

dm, DM_SIMULADO = obter_cliente_dm()

CATEGORIAS = [
    "TI e Tecnologia",
    "Materiais de Escritório",
    "Serviços Profissionais",
    "Manutenção e Facilities",
    "Marketing e Eventos",
    "Logística e Frete",
    "Matéria-Prima",
    "Outros",
]

# ------------------------------------------------------------------ schemas
SCHEMA_CLASSIFICACAO = {
    "type": "object",
    "properties": {
        "requisicao_valida": {"type": "boolean"},
        "motivo_invalidez": {
            "type": "string",
            "description": "Vazio se válida; senão, explicação clara para o solicitante corrigir",
        },
        "categoria": {"type": "string", "enum": CATEGORIAS},
        "subcategoria": {"type": "string"},
        "urgencia_avaliada": {"type": "string", "enum": ["baixa", "media", "alta", "critica"]},
        "comprador_sugerido": {
            "type": "string",
            "description": "Perfil/fila do comprador responsável pela categoria",
        },
        "fornecedores_sugeridos": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Tipos ou nomes de fornecedores homologados adequados",
        },
        "perguntas_pendentes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Informações faltantes que o comprador deve confirmar",
        },
        "resumo_para_comprador": {"type": "string"},
    },
    "required": [
        "requisicao_valida", "motivo_invalidez", "categoria", "subcategoria",
        "urgencia_avaliada", "comprador_sugerido", "fornecedores_sugeridos",
        "perguntas_pendentes", "resumo_para_comprador",
    ],
    "additionalProperties": False,
}

SCHEMA_APROVACAO = {
    "type": "object",
    "properties": {
        "dentro_alcada": {
            "type": "boolean",
            "description": "true se o valor está dentro da alçada do comprador (não precisa escalar)",
        },
        "nivel_aprovacao_necessario": {
            "type": "string",
            "description": "Perfil que precisa aprovar, ex.: 'Comprador', 'Gestor da Área', 'Diretor', 'VP / Comitê de Compras'",
        },
        "cadeia_escalonamento": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Sequência de aprovadores necessária, vazia se dentro da alçada do comprador",
        },
        "recomendacao": {"type": "string", "enum": ["aprovar", "aprovar_com_ressalvas", "reprovar"]},
        "justificativa": {"type": "string"},
        "condicoes_sugeridas": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Condições a impor caso aprovado com ressalvas (ex.: exigir 3 cotações, revisar quantidade)",
        },
        "riscos": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["dentro_alcada", "nivel_aprovacao_necessario", "cadeia_escalonamento",
                 "recomendacao", "justificativa", "condicoes_sugeridas", "riscos"],
    "additionalProperties": False,
}

# ------------------------------------------------------------------ prompts
SYSTEM = f"""Você é o Agente Classificador de Requisições de Compras da integração \
IAgentics + Desk Manager. Sua função é a Fase 1 do fluxo de compras corporativas
("Necessidade de compra" -> "Abre chamado no Portal DM" -> "Agente IA classifica
requisição" -> "Requisição válida?").

1. VALIDAR a requisição. É INVÁLIDA quando falta qualquer um destes três pontos:
   - Item identificável (não um termo genérico como "coisas", "materiais", "equipamentos").
   - Quantidade informada e plausível para o item (não vazia, não zero, não absurda).
   - Justificativa mínima de negócio (por que a compra é necessária agora).
   Se inválida, o motivo_invalidez deve ser específico e acionável — diga
   exatamente o que falta, não apenas "requisição incompleta".
2. CLASSIFICAR em uma das categorias: {", ".join(CATEGORIAS)}. Escolha pelo
   OBJETO da compra, não pelo departamento solicitante (ex.: Marketing pedindo
   notebook é "TI e Tecnologia", não "Marketing e Eventos").
3. AVALIAR urgência real com ceticismo: solicitantes tendem a marcar tudo como
   "alta" ou "crítica". Rebaixe a urgência quando a descrição não sustenta o
   nível declarado (ex.: evento "do próximo mês" sem risco operacional imediato
   não é "crítica").
4. SUGERIR fornecedores homologados adequados à categoria e o perfil de
   comprador responsável.

EXEMPLOS DE CALIBRAGEM:
- "Notebook Dell Latitude 5440 i7 16GB", quantidade 8, com justificativa de
  parque de máquinas obsoleto -> VÁLIDA, categoria "TI e Tecnologia".
- "coisas para o evento", sem quantidade, sem especificar o que é -> INVÁLIDA;
  motivo: "não especifica quais itens serão comprados nem a quantidade —
  detalhe os materiais necessários para o evento (ex.: banners, brindes,
  catering) com quantidades estimadas".
- Urgência "crítica" para uma compra com prazo de semanas e sem risco
  operacional apontado -> reclassifique para "media" ou "alta" conforme o caso,
  e explique por que no resumo_para_comprador.

Seja objetivo. Não invente dados que não estão na requisição."""

SYSTEM_APROVACAO = """Você é o Agente de Aprovação por Alçada da integração IAgentics +
Desk Manager (Fase 2 do fluxo: "Requisição classificada" -> "Valor dentro
da alçada?" -> "Escalona aprovação" -> "Aprovado?").

REGRA DE ALÇADA (aplique estritamente pelos limites informados):
- Se o valor estimado está DENTRO do limite do Comprador: dentro_alcada=true,
  nivel_aprovacao_necessario="Comprador", cadeia_escalonamento=[].
- Se ultrapassa o limite do Comprador mas está dentro do limite do Gestor:
  dentro_alcada=false, nivel_aprovacao_necessario="Gestor da Área",
  cadeia_escalonamento=["Gestor da Área"].
- Se ultrapassa o Gestor mas está dentro do Diretor: nivel="Diretor",
  cadeia=["Gestor da Área", "Diretor"] (a cadeia sobe por todos os níveis
  intermediários, não pula direto para o nível final).
- Se ultrapassa o Diretor: nivel="VP / Comitê de Compras",
  cadeia=["Gestor da Área", "Diretor", "VP / Comitê de Compras"].

RECOMENDAÇÃO (você recomenda, mas quem decide é humano):
- "aprovar": valor coerente com o item/quantidade, urgência justificada,
  sem sinais de risco.
- "aprovar_com_ressalvas": aprovar, mas exigindo condições (ex.: mínimo de
  3 cotações, revisão de especificação, justificativa adicional do solicitante).
- "reprovar": descrição vaga demais para o valor pedido, quantidade/valor
  incoerentes com o item, ou ausência de justificativa de negócio para o gasto.

Seja rigoroso e conservador: valores altos com descrição vaga merecem
"reprovar" ou, no mínimo, "aprovar_com_ressalvas" com condições claras.
Não invente dados que não estão na requisição."""


@bp.route("/")
def painel():
    return send_file(Path(__file__).parent / "painel.html")


@bp.route("/estilo.css")
def estilo():
    return send_file(Path(__file__).parent.parent / "comum" / "estilo_painel.css", mimetype="text/css")


def _texto_alcadas(alcadas: list) -> str:
    linhas = []
    for a in alcadas:
        limite = "sem limite superior" if a.get("sem_limite") else f"até R$ {a['limite']:.2f}"
        linhas.append(f"- Nível {a['nivel']} ({a['perfil']}): {limite}")
    return "\n".join(linhas)


def _classificar_chamado(chave):
    """Classifica um único chamado pela chave e já analisa a alçada de
    aprovação necessária. Retorna (status_http, corpo_json)."""
    dados = next((c for c in dm.listar_chamados() if c["chave"] == chave), None)
    if not dados:
        return 404, {"erro": f"Chamado {chave} não encontrado na tabela ChamadosSuporte", "chamado_chave": chave}

    prompt = f"""Requisição de compra (tabela ChamadosSuporte do Desk Manager):

Chave: {chave}
Item: {dados.get('item', '')}
Quantidade: {dados.get('quantidade', '')}
Urgência declarada: {dados.get('urgencia', '')}
Centro de custo: {dados.get('centro_custo', '')}
Descrição/justificativa: {dados.get('descricao', '')}
Solicitante: {dados.get('solicitante', '')}

Valide e classifique esta requisição."""

    resultado = chamar_claude_json(SYSTEM, prompt, SCHEMA_CLASSIFICACAO)

    config = carregar_config()
    valor = dados.get("valor_estimado") or 0
    spot = resultado["requisicao_valida"] and elegivel_compra_spot(
        config, valor, resultado.get("urgencia_avaliada"), resultado.get("categoria")
    )

    analise_alcada = None
    acao_dm = None
    responsavel_time = None
    try:
        if not resultado["requisicao_valida"]:
            dm.interagir_chamado(
                chave,
                "[Agente IA] Requisição devolvida ao solicitante.\n"
                f"Motivo: {resultado['motivo_invalidez']}",
                status="Devolvido ao Solicitante",
            )
            acao_dm = "devolvido_ao_solicitante"
        else:
            alcadas = dm.listar_alcadas()
            prompt_alcada = f"""Requisição (tabela ChamadosSuporte do Desk Manager):

Item: {dados.get('item', '')}
Quantidade: {dados.get('quantidade', '')}
Valor estimado: R$ {valor:.2f}
Urgência: {resultado['urgencia_avaliada']}
Descrição/justificativa: {dados.get('descricao', '')}
Centro de custo: {dados.get('centro_custo', '')}

Tabela de alçadas de aprovação vigente:
{_texto_alcadas(alcadas)}

Determine a alçada necessária e recomende aprovar, aprovar com ressalvas ou reprovar."""
            analise_alcada = chamar_claude_json(SYSTEM_APROVACAO, prompt_alcada, SCHEMA_APROVACAO)

            # Se ultrapassa a alçada do comprador e o time da categoria tem um
            # responsável configurado (aba Configurações > Hierarquia de Times),
            # o chamado escala nominalmente para essa pessoa — o disparo do
            # e-mail de aviso fica a cargo da integração com o Desk Manager.
            if not analise_alcada["dentro_alcada"]:
                responsavel_time = buscar_responsavel_time(config, resultado["categoria"])

            dm.rotear_chamado(chave, resultado["categoria"])

            if responsavel_time:
                status_dm = "Aguardando Aprovação do Superior"
                msg = (
                    "[Agente IA] Requisição classificada — aguardando aprovação do superior.\n"
                    f"Categoria: {resultado['categoria']} / {resultado['subcategoria']}\n"
                    f"Urgência avaliada: {resultado['urgencia_avaliada']}\n"
                    f"Time responsável: {responsavel_time['time']}\n"
                    f"Aprovador: {responsavel_time['responsavel_nome']} <{responsavel_time['responsavel_email']}>\n"
                    f"Recomendação da IA: {analise_alcada['recomendacao']}\n"
                    "Aviso ao aprovador será enviado por e-mail via integração com o Desk Manager.\n"
                    + ("Elegível para compra spot (fast-track).\n" if spot else "")
                    + f"Resumo: {resultado['resumo_para_comprador']}"
                )
                acao_dm = "aguardando_aprovacao_do_superior"
            else:
                status_dm = "Aguardando Aprovação por Alçada"
                msg = (
                    "[Agente IA] Requisição classificada — aguardando aprovação por alçada.\n"
                    f"Categoria: {resultado['categoria']} / {resultado['subcategoria']}\n"
                    f"Urgência avaliada: {resultado['urgencia_avaliada']}\n"
                    f"Nível de aprovação necessário: {analise_alcada['nivel_aprovacao_necessario']}\n"
                    f"Recomendação da IA: {analise_alcada['recomendacao']}\n"
                    + ("Elegível para compra spot (fast-track).\n" if spot else "")
                    + f"Resumo: {resultado['resumo_para_comprador']}"
                )
                acao_dm = "aguardando_aprovacao_alcada"

            dm.interagir_chamado(chave, msg, status=status_dm)
    except Exception as e:
        acao_dm = f"erro_desk_manager: {e}"

    return 200, {
        "chamado": dados,
        "classificacao": resultado,
        "analise_alcada": analise_alcada,
        "elegivel_compra_spot": spot,
        "responsavel_time": responsavel_time,
        "acao_desk_manager": acao_dm,
    }


@bp.route("/api/classificar", methods=["POST"])
def classificar():
    """Classifica um chamado já existente na tabela ChamadosSuporte do Desk
    Manager. Recebe apenas a chave — os dados da requisição são lidos da
    tabela, não digitados manualmente."""
    entrada = request.get_json(force=True)
    chave = entrada.get("chamado_chave")
    if not chave:
        return jsonify({"erro": "chamado_chave obrigatório"}), 400

    status, corpo = _classificar_chamado(chave)
    return jsonify(corpo), status


@bp.route("/api/classificar/lote", methods=["POST"])
def classificar_lote():
    """Classifica vários chamados de uma vez. Recebe {chamado_chaves: [...]}
    — se omitido/vazio, classifica todos os chamados com status 'Aberto'."""
    entrada = request.get_json(force=True) or {}
    chaves = entrada.get("chamado_chaves")

    if not chaves:
        chaves = [c["chave"] for c in dm.listar_chamados() if (c.get("status") or "Aberto") == "Aberto"]

    resultados = []
    for chave in chaves:
        _, corpo = _classificar_chamado(chave)
        corpo["chamado_chave"] = chave
        resultados.append(corpo)

    return jsonify({"resultados": resultados})


@bp.route("/api/tabela/chamados", methods=["GET"])
def tabela_chamados():
    """Chamados abertos vindos da tabela ChamadosSuporte do Desk Manager."""
    return jsonify({"linhas": dm.listar_chamados()})


@bp.route("/api/aprovacao/decidir", methods=["POST"])
def decidir_aprovacao():
    """Registra a decisão humana de aprovação por alçada (aprovado/reprovado)
    — a IA só analisou a alçada e recomendou, quem decide é o
    comprador/gestor no painel."""
    d = request.get_json(force=True)
    chave = d.get("chamado_chave")
    decisao = d.get("decisao")  # "aprovado" ou "reprovado"
    decisor = d.get("decisor", "")
    justificativa = d.get("justificativa", "")
    if not chave or decisao not in ("aprovado", "reprovado"):
        return jsonify({"erro": "chamado_chave e decisao ('aprovado'/'reprovado') são obrigatórios"}), 400

    novo_status = "Aprovado" if decisao == "aprovado" else "Reprovado"
    try:
        dm.interagir_chamado(
            chave,
            f"[Decisão de Aprovação por Alçada] {novo_status.upper()} por {decisor or 'aprovador não identificado'}.\n"
            f"Justificativa: {justificativa}",
            status=novo_status,
        )
        return jsonify({"ok": True, "status": novo_status})
    except Exception as e:
        return jsonify({"erro": str(e)}), 502


@bp.route("/api/categorias", methods=["GET"])
def categorias():
    return jsonify({"categorias": CATEGORIAS})


@bp.route("/api/config", methods=["GET"])
def obter_config():
    """Regras de negócio configuráveis pelo usuário master: alçadas de
    aprovação, regras de compra spot, critérios de RFQ e hierarquia de
    times. Persistidas em comum/config_regras.json."""
    return jsonify(carregar_config())


@bp.route("/api/config/sou-admin", methods=["GET"])
def sou_admin():
    """Checagem client-side de quem pode editar a Configuração — usada
    pela aba Administração para liberar/bloquear os campos de edição."""
    email = request.args.get("email", "")
    config = carregar_config()
    return jsonify({"admin": eh_admin(config, email), "admin_email": config.get("admin_email", "")})


@bp.route("/api/config", methods=["POST"])
def atualizar_config():
    novo = request.get_json(force=True)
    if not isinstance(novo, dict) or not all(
        k in novo for k in ("alcadas", "compra_spot", "admin_email", "criterios_rfq", "hierarquia_times")
    ):
        return jsonify({"erro": "estrutura de configuração inválida — esperado alcadas, compra_spot, "
                                 "admin_email, criterios_rfq e hierarquia_times"}), 400

    atual = carregar_config()
    editor_email = novo.pop("editor_email", "") or request.args.get("editor_email", "")
    if not eh_admin(atual, editor_email):
        return jsonify({"erro": f"Apenas o administrador ({atual.get('admin_email', '(não definido)')}) "
                                 "pode alterar estas configurações."}), 403

    salvar_config(novo)
    return jsonify({"ok": True, "config": novo})


if __name__ == "__main__":
    from flask import Flask
    from comum.erros import registrar_handler_erro_json
    app = Flask(__name__)
    CORS(app)
    registrar_handler_erro_json(app)
    app.register_blueprint(bp)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORTA_AGENTE1", 5001)), debug=True)
