"""Optional AI review of DDL. Uses only the standard library.

ollama:    a local model. Set OLLAMA_URL (default http://localhost:11434) and OLLAMA_MODEL.
anthropic: the Anthropic API. Set ANTHROPIC_API_KEY, and optionally ANTHROPIC_MODEL.
"""
import json
import os
import urllib.request

MAX_SQL_CHARS = 20000


def build_prompt(sql, findings):
    notes = "\n".join(f"- line {f.line} [{f.severity}] {f.rule}: {f.message}" for f in findings) or "- none"
    return (
        "You are reviewing PostgreSQL DDL for correctness, locking behavior, and migration safety.\n"
        "Static checks already found the items below. Confirm or dismiss each one briefly, then add "
        "anything else worth noting. Keep the answer under 200 words. Do not invent objects that are "
        "not in the DDL.\n\n"
        f"Static findings:\n{notes}\n\nDDL:\n```sql\n{sql[:MAX_SQL_CHARS]}\n```\n"
    )


def _ollama(prompt, model):
    base = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    body = json.dumps({"model": model or os.environ.get("OLLAMA_MODEL", "qwen3:14b"),
                       "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(base + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.load(resp)["response"]


def _anthropic(prompt, model):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = json.dumps({"model": model or os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5"),
                       "max_tokens": 1024,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.load(resp)
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


def review_with_llm(sql, findings, backend, model=None):
    prompt = build_prompt(sql, findings)
    if backend == "ollama":
        return _ollama(prompt, model)
    if backend == "anthropic":
        return _anthropic(prompt, model)
    raise ValueError(f"unknown backend: {backend}")
