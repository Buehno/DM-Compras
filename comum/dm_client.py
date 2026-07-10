"""Cliente da API do Desk Manager (api.desk.ms).

Fluxo de autenticação do Desk Manager:
  POST /Login/autenticar  com headers Authorization (chave) + PublicKey
  -> retorna token usado no header Authorization das demais chamadas.

Os nomes de campos dos chamados (Chave, TChamado, etc.) seguem o padrão
da API do Desk Manager; ajuste conforme a configuração da sua conta.
"""

import os
import requests

DESK_API_URL = os.environ.get("DESK_API_URL", "https://api.desk.ms")
DESK_AUTH_KEY = os.environ.get("DESK_AUTH_KEY", "")
DESK_PUBLIC_KEY = os.environ.get("DESK_PUBLIC_KEY", "")


class DeskManagerClient:
    def __init__(self):
        self.base_url = DESK_API_URL.rstrip("/")
        self._token = None

    # ------------------------------------------------------------------ auth
    def autenticar(self) -> str:
        resp = requests.post(
            f"{self.base_url}/Login/autenticar",
            headers={
                "Authorization": DESK_AUTH_KEY,
                "PublicKey": DESK_PUBLIC_KEY,
            },
            timeout=30,
        )
        resp.raise_for_status()
        # A API retorna o token como string JSON
        self._token = resp.json() if resp.text.startswith('"') else resp.text.strip('"')
        return self._token

    @property
    def token(self) -> str:
        if not self._token:
            self.autenticar()
        return self._token

    def _headers(self) -> dict:
        return {"Authorization": self.token, "Content-Type": "application/json"}

    # -------------------------------------------------------------- chamados
    def buscar_chamado(self, chave: str) -> dict:
        resp = requests.post(
            f"{self.base_url}/ChamadosSuporte/exibir",
            headers=self._headers(),
            json={"Chave": chave},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def interagir_chamado(self, chave: str, descricao: str, status: str = "") -> dict:
        """Registra uma interação no chamado (ex.: devolver ao solicitante,
        registrar mapa comparativo, decisão de fornecedor)."""
        payload = {
            "Chave": chave,
            "TChamado": {
                "Descricao": descricao,
                "TipoInteracao": "I",
            },
        }
        if status:
            payload["TChamado"]["NovoStatus"] = status
        resp = requests.post(
            f"{self.base_url}/ChamadosSuporte/interagir",
            headers=self._headers(),
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_fornecedores(self) -> list:
        resp = requests.post(
            f"{self.base_url}/CadastroFornecedor/listar",
            headers=self._headers(),
            json={},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_alcadas(self) -> list:
        """Tabela de alçadas de aprovação por valor. Endpoint/campos a
        confirmar na conta real do Desk Manager."""
        resp = requests.post(
            f"{self.base_url}/AlcadasAprovacao/listar",
            headers=self._headers(), json={}, timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_ocorrencias_fornecedor(self) -> list:
        """Tabela de entregas/qualidade por fornecedor. Endpoint/campos a
        confirmar na conta real do Desk Manager."""
        resp = requests.post(
            f"{self.base_url}/OcorrenciasFornecedor/listar",
            headers=self._headers(), json={}, timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_pedidos_compra(self) -> list:
        """Histórico de pedidos de compra do período, para Spend Analysis."""
        resp = requests.post(
            f"{self.base_url}/PedidosCompra/listar",
            headers=self._headers(), json={}, timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_contratos(self) -> list:
        """Tabela de Gestão de Contratos (vencimentos, SLA, valores)."""
        resp = requests.post(
            f"{self.base_url}/GestaoContratos/listar",
            headers=self._headers(), json={}, timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def listar_propostas_cotacao(self, chamado_chave: str | None = None) -> list:
        """Propostas recebidas em RFQ, opcionalmente filtradas por chamado."""
        resp = requests.post(
            f"{self.base_url}/PropostasCotacao/listar",
            headers=self._headers(),
            json={"ChamadoChave": chamado_chave} if chamado_chave else {},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def rotear_chamado(self, chave: str, categoria: str, operador: str = "") -> dict:
        """Roteia o chamado para o comprador da categoria (workflow por status)."""
        payload = {
            "Chave": chave,
            "TChamado": {
                "Categoria": categoria,
            },
        }
        if operador:
            payload["TChamado"]["Operador"] = operador
        resp = requests.post(
            f"{self.base_url}/ChamadosSuporte/alterar",
            headers=self._headers(),
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
