"""Redact credential-like text before it is printed, saved, or sent to a model."""
import re

_PATTERNS = [
    (re.compile(r"(?i)\w*(password|passwd|pwd|secret|token|api[_-]?key)\w*(\s*[:=]\s*)(\S+)"),
     lambda m: f"{m.group(0)[: m.group(0).index(m.group(2))]}{m.group(2)}***"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), lambda m: "***"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"), lambda m: "Bearer ***"),
    (re.compile(r"://[^:/\s]+:[^@/\s]+@"), lambda m: "://***:***@"),
]


def redact(text):
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


def contains_secret(text):
    return any(pattern.search(text) for pattern, _ in _PATTERNS)
