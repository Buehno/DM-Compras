"""Armazenamento em JSON das regras de negócio configuráveis pelo usuário
master: limite de validação do superior (Agente 1), alçadas de aprovação
(Agente 2) e regras de compra spot. Persistido em
comum/config_regras.json — os agentes leem deste arquivo em vez de valores
fixos no código, então uma alteração na tela de Configurações vale para
todos os agentes imediatamente.
"""

import json
import threading
from pathlib import Path

from comum import dados_simulados as ds

_ARQUIVO = Path(__file__).parent / "config_regras.json"
_LOCK = threading.Lock()

_PADRAO = {
    "alcadas": [dict(a) for a in ds.ALCADAS],
    "compra_spot": {
        "ativo": True,
        "limite_valor": 5000.00,
        "urgencia_minima": "alta",
        "categorias_permitidas": [
            "Materiais de Escritório",
            "TI e Tecnologia",
            "Manutenção e Facilities",
        ],
    },
}

_ORDEM_URGENCIA = {"baixa": 0, "media": 1, "alta": 2, "critica": 3}


def carregar_config() -> dict:
    with _LOCK:
        if not _ARQUIVO.exists():
            _ARQUIVO.write_text(json.dumps(_PADRAO, indent=2, ensure_ascii=False), encoding="utf-8")
            return json.loads(json.dumps(_PADRAO))
        return json.loads(_ARQUIVO.read_text(encoding="utf-8"))


def salvar_config(config: dict) -> dict:
    with _LOCK:
        _ARQUIVO.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return config


def elegivel_compra_spot(config: dict, valor, urgencia: str, categoria: str) -> bool:
    """Verifica se a requisição se enquadra nas regras de compra spot
    (fast-track, sem o fluxo completo de cotação) definidas na tela de
    Configurações."""
    regra = config.get("compra_spot", {})
    if not regra.get("ativo"):
        return False
    if valor is None or valor > regra.get("limite_valor", 0):
        return False
    nivel_min = _ORDEM_URGENCIA.get((regra.get("urgencia_minima") or "alta").lower(), 2)
    nivel_atual = _ORDEM_URGENCIA.get((urgencia or "").lower(), 0)
    if nivel_atual < nivel_min:
        return False
    categorias = regra.get("categorias_permitidas") or []
    if categorias and categoria not in categorias:
        return False
    return True
