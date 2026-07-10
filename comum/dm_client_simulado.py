"""Cliente Desk Manager SIMULADO — mesma interface de DeskManagerClient,
mas lê/escreve em comum/estado_simulado.json em vez de chamar a API real.
Permite rodar e testar os 3 agentes de ponta a ponta sem credenciais do Desk
Manager.

O estado é persistido em arquivo (não só em memória) porque cada agente roda
no seu próprio processo Python — sem isso, uma decisão tomada no Agente 1
(ex.: aprovar por alçada) nunca apareceria para o Agente 2, que roda em outro
processo com sua própria memória.

Ativado quando MODO_SIMULADO=true no .env (ou quando faltam DESK_AUTH_KEY /
DESK_PUBLIC_KEY).
"""

import copy
import json
import threading
from datetime import datetime
from pathlib import Path

from comum import dados_simulados as ds

_ARQUIVO = Path(__file__).parent / "estado_simulado.json"
_LOCK = threading.Lock()


def _estado_inicial() -> dict:
    return {
        "chamados": {c["chave"]: copy.deepcopy(c) for c in ds.CHAMADOS},
        "interacoes": {c["chave"]: [] for c in ds.CHAMADOS},
    }


def _carregar() -> dict:
    with _LOCK:
        if not _ARQUIVO.exists():
            estado = _estado_inicial()
            _ARQUIVO.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")
            return estado
        return json.loads(_ARQUIVO.read_text(encoding="utf-8"))


def _salvar(estado: dict) -> None:
    with _LOCK:
        _ARQUIVO.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")


class DeskManagerClientSimulado:
    """Stub que imita DeskManagerClient para demonstração/testes."""

    def autenticar(self) -> str:
        return "token-simulado"

    @property
    def token(self) -> str:
        return "token-simulado"

    def buscar_chamado(self, chave: str) -> dict:
        estado = _carregar()
        chamado = estado["chamados"].get(chave)
        if not chamado:
            raise ValueError(f"Chamado {chave} não encontrado na base simulada")
        return {"chamado": chamado, "interacoes": estado["interacoes"].get(chave, [])}

    def interagir_chamado(self, chave: str, descricao: str, status: str = "") -> dict:
        estado = _carregar()
        estado["interacoes"].setdefault(chave, []).append({
            "data": datetime.now().isoformat(timespec="seconds"),
            "descricao": descricao,
            "novo_status": status or None,
        })
        if status and chave in estado["chamados"]:
            estado["chamados"][chave]["status"] = status
        _salvar(estado)
        return {"ok": True, "simulado": True}

    def rotear_chamado(self, chave: str, categoria: str, operador: str = "") -> dict:
        estado = _carregar()
        if chave in estado["chamados"]:
            estado["chamados"][chave]["categoria"] = categoria
            if operador:
                estado["chamados"][chave]["operador"] = operador
        _salvar(estado)
        return {"ok": True, "simulado": True}

    # -------------------------------------------------- extras p/ demo/UI
    def listar_chamados(self) -> list:
        return list(_carregar()["chamados"].values())

    def listar_interacoes(self, chave: str) -> list:
        return _carregar()["interacoes"].get(chave, [])

    def listar_fornecedores(self) -> list:
        return copy.deepcopy(ds.FORNECEDORES)

    def listar_alcadas(self) -> list:
        """Tabela de alçadas de aprovação por valor (usada pelo Agente 1).
        Lida de comum/config_regras.json — editável na tela de Configurações
        do Agente 1, não mais fixa no código."""
        from comum.config_store import carregar_config
        return copy.deepcopy(carregar_config()["alcadas"])

    def listar_ocorrencias_fornecedor(self) -> list:
        """Tabela OcorrenciasFornecedor (entregas, SLA, qualidade, NPS)."""
        return copy.deepcopy(ds.OCORRENCIAS_FORNECEDOR)

    def listar_pedidos_compra(self) -> list:
        """Tabela PedidosCompra do período (para Spend Analysis)."""
        return copy.deepcopy(ds.PEDIDOS_COMPRA)

    def listar_contratos(self) -> list:
        """Tabela GestaoContratos."""
        return copy.deepcopy(ds.CONTRATOS)

    def listar_propostas_cotacao(self, chamado_chave: str | None = None) -> list:
        """Tabela PropostasCotacao (RFQ) — opcionalmente filtrada por chamado."""
        propostas = copy.deepcopy(ds.PROPOSTAS_COTACAO)
        if chamado_chave:
            propostas = [p for p in propostas if p["chamado_chave"] == chamado_chave]
        return propostas
