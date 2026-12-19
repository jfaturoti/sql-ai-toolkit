"""Static checks for PostgreSQL DDL.

These are heuristics built on regular expressions. They are not a SQL parser, so each
finding is a prompt to look, not a verdict.
"""
import re
from dataclasses import asdict, dataclass


@dataclass
class Finding:
    rule: str
    severity: str  # info | warning | error
    line: int
    message: str

    def to_dict(self):
        return asdict(self)


def _blank(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def strip_comments(sql):
    """Replace comments with spaces so line numbers stay correct."""
    sql = re.sub(r"/\*.*?\*/", _blank, sql, flags=re.S)
    return re.sub(r"--[^\n]*", _blank, sql)


def statements(sql):
    """Yield (line, text) for each statement, where line is the statement's first token."""
    clean = strip_comments(sql)
    for m in re.finditer(r"[^;]+;?", clean):
        text = m.group(0)
        stripped = text.strip().rstrip(";").strip()
        if not stripped:
            continue
        leading = text[: len(text) - len(text.lstrip())]
        line = clean[: m.start()].count("\n") + 1 + leading.count("\n")
        yield line, stripped


COL_KEYWORDS = {"CONSTRAINT", "FOREIGN", "PRIMARY", "UNIQUE", "CHECK", "EXCLUDE", "LIKE"}
FK_COLUMN = re.compile(r"\b(\w+)\s+[^,()]*?\bREFERENCES\b", re.I)
INDEX = re.compile(
    r"CREATE\s+(UNIQUE\s+)?INDEX\s+(CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?:\S+\s+)?"
    r"ON\s+(?:ONLY\s+)?([\w.]+)\s+(?:USING\s+(\w+)\s*)?\((.*)\)",
    re.I | re.S,
)


def check(sql):
    findings = []
    jsonb_tables = {}  # table -> first line that declares a jsonb column
    fk_cols = {}       # table -> [(line, column)]
    indexes = []       # dicts: table, method, first_col, line

    for line, s in statements(sql):
        create = re.match(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w.]+)", s, re.I)
        alter = re.match(r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?([\w.]+)", s, re.I)
        target = create or alter
        table = target.group(1).lower() if target else None

        if table and re.search(r"\bjsonb\b", s, re.I):
            jsonb_tables.setdefault(table, line)

        if create:
            open_paren = s.find("(")
            if open_paren != -1:
                body = s[open_paren:]
                base = line + s[:open_paren].count("\n")
                for m in FK_COLUMN.finditer(body):
                    col = m.group(1)
                    if col.upper() in COL_KEYWORDS:
                        continue
                    where = base + body[:m.start()].count("\n")
                    fk_cols.setdefault(table, []).append((where, col.lower()))
                for m in re.finditer(r"\b(?:PRIMARY\s+KEY|UNIQUE)\s*\((\w+)", body, re.I):
                    indexes.append({"table": table, "method": "btree",
                                    "first_col": m.group(1).lower(), "line": line})

        if table:
            for m in re.finditer(r"FOREIGN\s+KEY\s*\((\w+)\)", s, re.I):
                fk_cols.setdefault(table, []).append((line, m.group(1).lower()))

        if alter:
            if (re.search(r"ADD\s+COLUMN\s+\w+\s+[^,;]*\bNOT\s+NULL\b", s, re.I)
                    and not re.search(r"\bDEFAULT\b", s, re.I)):
                findings.append(Finding("R005", "error", line,
                                        "ADD COLUMN ... NOT NULL without DEFAULT fails on a table that has rows"))

        index = INDEX.match(s)
        if index:
            first = re.match(r"\s*(\w+)", index.group(5) or "")
            indexes.append({"table": index.group(3).lower(),
                            "method": (index.group(4) or "btree").lower(),
                            "first_col": first.group(1).lower() if first else "",
                            "line": line})
            if not index.group(2):
                findings.append(Finding("R004", "info", line,
                                        "CREATE INDEX without CONCURRENTLY blocks writes while it builds on an existing table; fine for a new table"))

        if re.search(r"\bGRANT\b.*\bTO\s+PUBLIC\b", s, re.I | re.S):
            findings.append(Finding("R007", "error", line,
                                    "GRANT ... TO PUBLIC gives every database role this privilege"))

        if re.match(r"(DROP\s+(TABLE|SCHEMA|COLUMN)|TRUNCATE)\b", s, re.I):
            findings.append(Finding("R008", "warning", line,
                                    "destructive statement: confirm it is intended and that a backup exists"))

        if re.match(r"CREATE\s+(OR\s+REPLACE\s+)?VIEW\b", s, re.I) and re.search(r"\bSELECT\s+\*", s, re.I):
            findings.append(Finding("R009", "warning", line,
                                    "view uses SELECT *; a later column change alters what the view exposes"))

        for m in re.finditer(
                r"\b(\w*(?:price|amount|balance|total|cost|fee)\w*)\s+(?:FLOAT\d*|REAL|DOUBLE\s+PRECISION)\b",
                s, re.I):
            findings.append(Finding("R006", "warning", line + s[:m.start()].count("\n"),
                                    f"'{m.group(1)}' is stored as floating point; use NUMERIC for money"))

    gin_tables = {i["table"] for i in indexes if i["method"] == "gin"}
    for table, line in jsonb_tables.items():
        if table not in gin_tables:
            findings.append(Finding("R001", "info", line,
                                    f"jsonb on {table} has no GIN index in this file; add one if you query it with @>, ? or similar"))

    for i in indexes:
        if i["method"] == "brin":
            findings.append(Finding("R002", "info", i["line"],
                                    f"BRIN index on {i['table']}({i['first_col']}) helps only if rows are stored in that column's order; check pg_stats.correlation first"))

    for table, cols in fk_cols.items():
        for line, col in cols:
            covered = any(i["table"] == table and i["first_col"] == col for i in indexes)
            if not covered:
                findings.append(Finding("R003", "warning", line,
                                        f"foreign key {table}.{col} has no index that starts with {col}; deletes and joins on the parent scan the child table"))

    return sorted(findings, key=lambda f: (f.line, f.rule))
