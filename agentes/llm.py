"""Cliente LLM minimo (API de Anthropic). Sin API key, el sistema usa modo simulado."""
import json
import os
import re
import urllib.request

MODELO = os.getenv("LLM_MODEL", "claude-sonnet-4-6")


def disponible() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def preguntar(system: str, prompt: str, max_tokens: int = 3000) -> str:
    cuerpo = json.dumps({
        "model": MODELO,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=cuerpo,
        headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as r:  # nosec B310
        data = json.load(r)
    return "".join(b.get("text", "") for b in data["content"])


def limpiar_codigo(texto: str) -> str:
    m = re.search(r"```(?:python)?\n(.*?)```", texto, re.S)
    return (m.group(1) if m else texto).strip() + "\n"
