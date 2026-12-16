"""Rebuild tests/expected.json after a deliberate change to the data or queries.

Run:  python tests/make_expected.py
"""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
con = duckdb.connect()
schema = (ROOT / "schema.sql").read_text().replace("{dir}", str(ROOT / "data") + "/")
for stmt in schema.split(";"):
    code = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
    if code:
        con.execute(code)
out = {}
for q in json.loads((ROOT / "queries.json").read_text()):
    rows = con.execute(q["sql"]).fetchall()
    out[q["id"]] = {"rows": len(rows), "first_row": [str(v) for v in rows[0]]}
(ROOT / "tests" / "expected.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps(out, indent=2))
