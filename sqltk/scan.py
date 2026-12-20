"""Scan a repo for jsonb/GIN/GiST/BRIN usage and for AI coding tool signals.

It reports where things were found and does not judge the quality of the work.
Lines are redacted before they are stored, so credentials in the source are not repeated in reports.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter

from .redact import redact

SOURCE_EXT = {".sql", ".py", ".js", ".ts", ".java", ".go", ".rb", ".cs", ".php"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}

DB_PATTERNS = [
    ("jsonb", r"\bjsonb\b"),
    ("gin", r"\bUSING\s+gin\b"),
    ("gist", r"\bUSING\s+gist\b"),
    ("brin", r"\bUSING\s+brin\b"),
    ("jsonb_path_ops", r"\bjsonb_path_ops\b"),
]

AI_FILES = {
    ".cursorrules": "Cursor",
    "CLAUDE.md": "Claude Code",
    ".github/copilot-instructions.md": "Copilot",
}
AI_DIR_PREFIXES = {".cursor/rules/": "Cursor"}
AI_TRAILERS = [
    (r"Co-authored-by:\s*Claude", "Claude Code"),
    (r"Generated with \[?Claude Code", "Claude Code"),
    (r"Co-authored-by:.*Copilot", "Copilot"),
    (r"Co-authored-by:.*Cursor", "Cursor"),
]


def iter_files(root):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield os.path.join(dirpath, name)


def scan_files(root):
    hits = []
    for path in iter_files(root):
        base = os.path.dirname(root) if os.path.isfile(root) else root
        rel = os.path.relpath(path, base).replace(os.sep, "/")

        for key, tool in AI_FILES.items():
            if rel == key or rel.endswith("/" + key):
                hits.append({"kind": "file", "tool": tool, "file": rel})
        for prefix, tool in AI_DIR_PREFIXES.items():
            if rel.startswith(prefix) or ("/" + prefix) in ("/" + rel):
                hits.append({"kind": "file", "tool": tool, "file": rel})

        if os.path.splitext(path)[1] not in SOURCE_EXT:
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for number, text in enumerate(lines, 1):
            for name, pattern in DB_PATTERNS:
                if re.search(pattern, text, re.I if name != "jsonb_path_ops" else 0):
                    hits.append({"kind": "pattern", "pattern": name, "file": rel,
                                 "line": number, "text": redact(text.strip()[:160])})
    return hits


def scan_commits(root):
    try:
        out = subprocess.run(
            ["git", "-C", root, "log", "--all", "--format=%H%x1f%an%x1f%B%x1e"],
            capture_output=True, text=True, check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    hits = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, _, rest = record.partition("\x1f")
        author, _, body = rest.partition("\x1f")
        for pattern, tool in AI_TRAILERS:
            if re.search(pattern, body, re.I):
                hits.append({"kind": "commit", "tool": tool, "commit": sha[:12],
                             "author": author, "matched": pattern})
    return hits


def scan(root):
    hits = scan_files(root)
    return {
        "root": os.path.abspath(root),
        "db_patterns": [h for h in hits if h["kind"] == "pattern"],
        "ai_signals": [h for h in hits if h["kind"] == "file"] + scan_commits(root),
    }


def render(report):
    lines = [f"Scanned: {report['root']}", "", "Database patterns:"]
    counts = Counter(h["pattern"] for h in report["db_patterns"])
    for name, _ in DB_PATTERNS:
        lines.append(f"  {name}: {counts.get(name, 0)} occurrence(s)")
    for h in report["db_patterns"]:
        lines.append(f"    {h['file']}:{h['line']}  [{h['pattern']}]  {h['text']}")
    lines += ["", "AI coding tool signals:"]
    if not report["ai_signals"]:
        lines.append("  none found")
    for h in report["ai_signals"]:
        if h["kind"] == "file":
            lines.append(f"    {h['tool']}: file {h['file']}")
        else:
            lines.append(f"    {h['tool']}: commit {h['commit']} by {h['author']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Find jsonb/GIN/GiST/BRIN usage and AI coding tool signals in a repo.")
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)
    report = scan(args.path)
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
