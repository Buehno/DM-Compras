"""Armazenamento em JSON das regras de negócio configuráveis pelo usuário
master: limite de validação do superior (Agente 1), alçadas de aprovação
(Agente 2) e regras de compra spot. Persistido em
comum/config_regras.json — os agentes leem deste arquivo em vez de valores
fixos no código, então uma alteração na tela de Configurações vale para
todos os agentes imediatamente.

Também guarda as configurações restritas ao usuário administrador:
  - admin_email: único e-mail autorizado a alterar esta configuração
    (POST /api/config exige editor_email igual a este valor).
  - criterios_rfq: critérios padrão usados pelo Agente 2 ao montar a RFQ.
  - hierarquia_times: por categoria, quem é o responsável (nome + e-mail)
    que deve aprovar quando a requisição escalar acima da alçada do
    comprador — o e-mail de notificação em si é responsabilidade da
    integração com o Desk Manager, aqui só guardamos o destinatário.
"""

import json
import threading
from pathlib import Path

from comum import dados_simulados as ds

_ARQUIVO = Path(__file__).parent / "config_regras.json"
_LOCK = threading.Lock()

_PADRAO = {
    "admin_email": "ronaldo.bueno@iagentics.com.br",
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
    "criterios_rfq": [
        "Preço",
        "Prazo de entrega",
        "TCO (custo total de propriedade)",
        "Condições de pagamento",
        "Garantia",
    ],
    "hierarquia_times": [
        {"categoria": "TI e Tecnologia", "time": "Time de TI",
         "responsavel_nome": "Ronaldo Bueno", "responsavel_email": "ronaldo.bueno@iagentics.com.br"},
        {"categoria": "Materiais de Escritório", "time": "Time de Facilities",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Serviços Profissionais", "time": "Time de Serviços",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Manutenção e Facilities", "time": "Time de Facilities",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Marketing e Eventos", "time": "Time de Marketing",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Logística e Frete", "time": "Time de Logística",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Matéria-Prima", "time": "Time de Suprimentos",
         "responsavel_nome": "", "responsavel_email": ""},
        {"categoria": "Outros", "time": "Time de Compras",
         "responsavel_nome": "", "responsavel_email": ""},
    ],
}

_ORDEM_URGENCIA = {"baixa": 0, "media": 1, "alta": 2, "critica": 3}


def carregar_config() -> dict:
    with _LOCK:
        if not _ARQUIVO.exists():
            _ARQUIVO.write_text(json.dumps(_PADRAO, indent=2, ensure_ascii=False), encoding="utf-8")
            return json.loads(json.dumps(_PADRAO))
        salvo = json.loads(_ARQUIVO.read_text(encoding="utf-8"))
        # Preenche com os padrões as chaves que ainda não existem em um
        # config_regras.json salvo antes desta versão (ex.: admin_email,
        # criterios_rfq, hierarquia_times) — sem isso, um arquivo já
        # persistido em produção ficaria travado sem administrador.
        faltantes = {k: v for k, v in _PADRAO.items() if k not in salvo}
        if faltantes:
            salvo.update(json.loads(json.dumps(faltantes)))
            _ARQUIVO.write_text(json.dumps(salvo, indent=2, ensure_ascii=False), encoding="utf-8")
        return salvo


def salvar_config(config: dict) -> dict:
    with _LOCK:
        _ARQUIVO.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return config


def eh_admin(config: dict, email: str) -> bool:
    """Compara sem diferenciar maiúsculas/espaços — e-mail é o único
    mecanismo de autorização desta demo; a autenticação real (login,
    SSO) fica a cargo da integração com o Desk Manager."""
    admin = (config.get("admin_email") or "").strip().lower()
    candidato = (email or "").strip().lower()
    return bool(admin) and admin == candidato


def buscar_responsavel_time(config: dict, categoria: str) -> dict | None:
    """Responsável (nome + e-mail) configurado para aprovar requisições
    da categoria informada quando o valor ultrapassa a alçada do
    comprador. Retorna None se a categoria não tem responsável definido
    (nome ou e-mail em branco) — nesse caso o fluxo cai de volta na
    alçada genérica por perfil."""
    for linha in config.get("hierarquia_times", []):
        if linha.get("categoria") == categoria:
            if (linha.get("responsavel_nome") or "").strip() and (linha.get("responsavel_email") or "").strip():
                return linha
            return None
    return None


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
