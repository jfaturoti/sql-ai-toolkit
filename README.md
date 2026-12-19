# sql-ai-toolkit

Two tools for PostgreSQL work, sharing one package. Standard library only, so there's nothing to install beyond Python 3.9+.

## `sqltk.scan`: what's in a repo

Reports where a repo uses `jsonb`, GIN, GiST, BRIN, and `jsonb_path_ops`, with file and line references. It also reports AI coding tool signals: `.cursorrules` and `.cursor/rules/` (Cursor), `CLAUDE.md` (Claude Code), `.github/copilot-instructions.md` (Copilot), and commit trailers such as `Co-authored-by: Claude`.

```bash
python -m sqltk.scan /path/to/repo
python -m sqltk.scan /path/to/repo --json
```

The scanner reports what it finds and does not judge the quality of the work. AI signals are clues, not proof: a file can be left over from an old setup, and trailers can be added by hand.

## `sqltk.review`: static DDL checks

```bash
python -m sqltk.review examples/schema.sql
python -m sqltk.review examples/schema.sql --json
```

| Rule | Severity | What it flags |
|---|---|---|
| R001 | info | `jsonb` column on a table with no GIN index in the same file |
| R002 | info | BRIN index; it helps only if rows are stored in that column's order |
| R003 | warning | Foreign key with no index starting with that column |
| R004 | info | `CREATE INDEX` without `CONCURRENTLY` (locks writes on existing tables) |
| R005 | error | `ADD COLUMN ... NOT NULL` without `DEFAULT` |
| R006 | warning | Money-like column stored as `FLOAT`, `REAL`, or `DOUBLE PRECISION` |
| R007 | error | `GRANT ... TO PUBLIC` |
| R008 | warning | `DROP` or `TRUNCATE` |
| R009 | warning | View using `SELECT *` |

The exit code is 2 when any error is found, so CI can fail on it.

### Optional AI review

Add `--llm` to have a model comment on the DDL after the static checks:

```bash
# Local model through Ollama
OLLAMA_MODEL=qwen3:14b python -m sqltk.review examples/schema.sql --llm ollama

# Anthropic API
ANTHROPIC_API_KEY=... python -m sqltk.review examples/schema.sql --llm anthropic
```

The AI review sends the DDL to whichever backend you choose. Use `ollama` if the DDL must stay on your machine. Keep API keys in environment variables, never in files in the repo.

## Limits

These are regex heuristics, not a SQL parser. Table names are compared as written, so `public.t` and `t` count as different tables. Expressions in index definitions are matched by their first identifier only.

## Use and consent

Run the scanner only on repos you own or have permission to review. Where the person whose work is being reviewed is not you, tell them before you run it. The report describes where patterns occur. It is not a measure of skill, and AI-tool signals are weak clues that should not be used alone to make a hiring or performance decision.

## Guardrails

- Lines with credential-like text (`password=`, `token=`, `api_key=`, AWS access keys, `Bearer` tokens, and passwords in connection strings) are redacted before they are printed or saved.
- The AI review is off by default. When you turn it on, the tool first prints which endpoint receives the file. It refuses to send a file that contains credential-like text.

## Tests

```bash
python -m unittest discover -s tests -v
```

CI runs the same command on every push (`.github/workflows/ci.yml`).
