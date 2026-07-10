"""Helper para chamadas ao Claude com saída estruturada (JSON Schema).

Usa claude-opus-4-8 com adaptive thinking. A resposta é garantida
válida contra o schema via output_config.format (structured outputs).
"""

import json
import anthropic

MODEL = "claude-opus-4-8"

_client = None


def _obter_cliente() -> anthropic.Anthropic:
    """Instancia o cliente sob demanda (não na importação do módulo) para
    que a falta de ANTHROPIC_API_KEY vire um erro claro na primeira chamada
    em vez de derrubar o processo inteiro na inicialização."""
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # lê ANTHROPIC_API_KEY do ambiente
    return _client


def chamar_claude_json(system: str, prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
    """Chama o Claude e retorna dict validado contra o schema.

    Erros da API (chave ausente/inválida, rate limit, timeout, resposta sem
    bloco de texto ou JSON malformado) são convertidos em RuntimeError com
    mensagem clara — a rota Flask que chamou isso deve responder JSON com o
    erro em vez de deixar a exceção virar uma página HTML de erro."""
    try:
        response = _obter_cliente().messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            system=[{
                "type": "text",
                "text": system,
                "cache_control": {"type": "ephemeral"},
            }],
            output_config={
                "format": {
                    "type": "json_schema",
                    "schema": schema,
                }
            },
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.APIError as e:
        raise RuntimeError(f"Erro na API da Anthropic: {e}") from e

    texto = next((b.text for b in response.content if b.type == "text"), None)
    if texto is None:
        raise RuntimeError(
            f"Resposta do Claude sem bloco de texto (stop_reason={response.stop_reason!r}) "
            "— provavelmente atingiu o limite de max_tokens antes de terminar."
        )
    try:
        return json.loads(texto)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Resposta do Claude não é um JSON válido: {e}") from e
