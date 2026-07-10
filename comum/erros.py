"""Handler de erro compartilhado: garante que toda rota Flask responda JSON
mesmo em erro (404, exceção não tratada, erro da API do Claude, etc.) —
nunca a página HTML padrão do Flask/Werkzeug, que quebra o `resp.json()`
dos painéis com 'Unexpected token < ... is not valid JSON'.
"""

from flask import jsonify
from werkzeug.exceptions import HTTPException


def registrar_handler_erro_json(app) -> None:
    @app.errorhandler(Exception)
    def _erro_em_json(e):
        if isinstance(e, HTTPException):
            return jsonify({"erro": e.description}), e.code
        app.logger.exception("Erro não tratado")
        return jsonify({"erro": str(e) or e.__class__.__name__}), 500
