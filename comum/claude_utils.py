"""Helper para chamadas ao Claude com saída estruturada (JSON Schema).

Usa claude-opus-4-8 com adaptive thinking. A resposta é garantida
válida contra o schema via output_config.format (structured outputs).
"""

import json
import anthropic

MODEL = "claude-opus-4-8"

_client = anthropic.Anthropic()  # lê ANTHROPIC_API_KEY do ambiente


def chamar_claude_json(system: str, prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
    """Chama o Claude e retorna dict validado contra o schema."""
    response = _client.messages.create(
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
    texto = next(b.text for b in response.content if b.type == "text")
    return json.loads(texto)
