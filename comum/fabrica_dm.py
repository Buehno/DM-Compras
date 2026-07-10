"""Escolhe o cliente Desk Manager: real (API) ou simulado (dados de tabelas
de exemplo), conforme variáveis de ambiente.

MODO_SIMULADO=true            -> força o cliente simulado
(sem DESK_AUTH_KEY/DESK_PUBLIC_KEY) -> cai automaticamente no simulado
"""

import os


def obter_cliente_dm():
    modo_simulado = os.environ.get("MODO_SIMULADO", "").lower() in ("1", "true", "sim")
    tem_credenciais = bool(os.environ.get("DESK_AUTH_KEY")) and bool(os.environ.get("DESK_PUBLIC_KEY"))

    if modo_simulado or not tem_credenciais:
        from comum.dm_client_simulado import DeskManagerClientSimulado
        return DeskManagerClientSimulado(), True

    from comum.dm_client import DeskManagerClient
    return DeskManagerClient(), False
