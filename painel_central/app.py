"""PAINEL CENTRAL — processo único que hospeda o painel central e os 3
agentes (como Blueprints Flask) sob /agente1, /agente2, /agente3.

Um processo só, uma porta só — sem subprocess, sem portas internas
separadas, sem estado espalhado entre processos/containers. É o que deve
rodar em produção (Railway ou qualquer PaaS): só precisa de UM serviço web
ouvindo em $PORT.

Executar da raiz do projeto:
  local (dev):  python -m painel_central.app        # http://localhost:5000
  produção:     gunicorn painel_central.app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, send_file
from flask_cors import CORS

load_dotenv()

from agente1_classificador.app import bp as bp_agente1
from agente2_cotacao.app import bp as bp_agente2
from agente3_monitoramento.app import bp as bp_agente3
from comum.erros import registrar_handler_erro_json

app = Flask(__name__)
CORS(app)
registrar_handler_erro_json(app)

RAIZ = Path(__file__).parent.parent

app.register_blueprint(bp_agente1, url_prefix="/agente1")
app.register_blueprint(bp_agente2, url_prefix="/agente2")
app.register_blueprint(bp_agente3, url_prefix="/agente3")

AGENTES = [
    {"id": "agente1", "nome": "Agente 1 — Classificação & Aprovação por Alçada", "prefixo": "/agente1/"},
    {"id": "agente2", "nome": "Agente 2 — Cotação RFQ & Mapa Comparativo", "prefixo": "/agente2/"},
    {"id": "agente3", "nome": "Agente 3 — Monitoramento & Contratos", "prefixo": "/agente3/"},
]


@app.route("/")
def painel():
    return send_file(Path(__file__).parent / "painel.html")


@app.route("/estilo.css")
def estilo():
    return send_file(RAIZ / "comum" / "estilo_painel.css", mimetype="text/css")


@app.route("/api/agentes", methods=["GET"])
def listar_agentes():
    return jsonify({"agentes": AGENTES})


@app.route("/api/diagnostico", methods=["GET"])
def diagnostico():
    """Checagem rápida de ambiente sem expor segredos — usar para confirmar
    que as variáveis necessárias estão presentes no serviço em produção."""
    chave = os.environ.get("ANTHROPIC_API_KEY", "")
    return jsonify({
        "anthropic_api_key_presente": bool(chave),
        "anthropic_api_key_prefixo": (chave[:7] + "...") if chave else None,
        "anthropic_api_key_formato_valido": chave.startswith("sk-ant-") if chave else False,
        "modo_simulado": os.environ.get("MODO_SIMULADO", "(não definido)"),
        "porta": os.environ.get("PORT", "(não definido — Railway deveria injetar)"),
    })


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", os.environ.get("PORTA_HUB", 5000)))
    app.run(host="0.0.0.0", port=porta, debug=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true"))
