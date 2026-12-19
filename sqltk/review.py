"""Review a PostgreSQL DDL file with static rules, and optionally an AI model."""
import argparse
import json
import sys

from .llm import review_with_llm
from .redact import contains_secret
from .rules import check

ENDPOINTS = {"ollama": "the Ollama server (OLLAMA_URL, default localhost)",
             "anthropic": "the Anthropic API (api.anthropic.com)"}


def render(findings):
    return "\n".join(f"line {f.line:<4} {f.severity:<8} {f.rule}  {f.message}" for f in findings)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Review PostgreSQL DDL with static rules, optionally with an AI model.")
    parser.add_argument("file")
    parser.add_argument("--llm", choices=["none", "ollama", "anthropic"], default="none")
    parser.add_argument("--model", help="model name for the chosen backend")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    with open(args.file, encoding="utf-8") as f:
        sql = f.read()
    findings = check(sql)
    review = None
    if args.llm != "none":
        if contains_secret(sql):
            print("refusing to send: the file contains credential-like text. Remove it, then retry.", file=sys.stderr)
            return 3
        print(f"sending this file to {ENDPOINTS[args.llm]}", file=sys.stderr)
        review = review_with_llm(sql, findings, args.llm, args.model)

    if args.json:
        out = {"findings": [f.to_dict() for f in findings]}
        if review is not None:
            out["llm_review"] = review
        print(json.dumps(out, indent=2))
    else:
        print(render(findings) or "no static findings")
        if review is not None:
            print("\nAI review:\n" + review)

    return 2 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
