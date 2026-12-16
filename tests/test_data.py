"""Checks that the data is reproducible, the built-in patterns are there,
and every starter query runs and returns the expected numbers.

Run:  pytest -q
"""

import gzip
import hashlib
import json
from pathlib import Path

import duckdb
import pytest

import generate_data as gen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
QUERIES = json.loads((ROOT / "queries.json").read_text())
EXPECTED = json.loads((ROOT / "tests" / "expected.json").read_text())


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    schema = (ROOT / "schema.sql").read_text().replace("{dir}", str(DATA) + "/")
    for stmt in schema.split(";"):
        code = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
        if code:
            c.execute(code)
    return c


def test_generator_is_reproducible(tmp_path):
    """Running the generator again gives the same data as the committed files.

    Compares the decompressed CSV, since gzip output can differ slightly
    between zlib versions even when the data is identical.
    """
    gen.write(gen.build(), tmp_path)
    for name in ("brands", "videos", "comments"):
        new = gzip.decompress((tmp_path / f"{name}.csv.gz").read_bytes())
        old = gzip.decompress((DATA / f"{name}.csv.gz").read_bytes())
        assert hashlib.sha256(new).hexdigest() == hashlib.sha256(old).hexdigest(), name


def test_row_counts(con):
    assert con.execute("SELECT COUNT(*) FROM brands").fetchall()[0][0] == 12
    assert con.execute("SELECT COUNT(*) FROM videos").fetchall()[0][0] == gen.N_VIDEOS
    top = con.execute("SELECT COUNT(*) FROM comments WHERE parent_comment_id IS NULL").fetchall()[0][0]
    assert top == gen.N_COMMENTS


def test_every_callout_points_at_a_real_comment(con):
    orphans = con.execute("""
        SELECT COUNT(*) FROM comments c
        LEFT JOIN comments p ON p.comment_id = c.parent_comment_id
        WHERE c.is_ai_callout AND (p.comment_id IS NULL OR p.posted_at > c.posted_at)
    """).fetchall()[0][0]
    assert orphans == 0


def first_col_to_last(con, query_id):
    q = next(q for q in QUERIES if q["id"] == query_id)
    return {row[0]: row[-1] for row in con.execute(q["sql"]).fetchall()}


def test_negative_comments_draw_more_callouts(con):
    r = first_col_to_last(con, "callout_by_sentiment")
    assert r["Negative"] > r["Neutral"] > r["Positive"]


def test_callouts_rise_over_time(con):
    first, last = con.execute("""
        SELECT AVG(is_ai_callout::INT) FILTER (WHERE year(posted_at) = 2023),
               AVG(is_ai_callout::INT) FILTER (WHERE year(posted_at) = 2026)
        FROM comments
    """).fetchall()[0]
    assert last > 2 * first


def test_called_out_comments_get_more_likes(con):
    q = next(q for q in QUERIES if q["id"] == "likes_called_out")
    avg = {row[0]: row[2] for row in con.execute(q["sql"]).fetchall()}
    assert avg["Called out"] > avg["Not called out"]


@pytest.mark.parametrize("q", QUERIES, ids=[q["id"] for q in QUERIES])
def test_starter_query_matches_expected(con, q):
    rows = con.execute(q["sql"]).fetchall()
    assert len(rows) == EXPECTED[q["id"]]["rows"]
    assert [str(v) for v in rows[0]] == EXPECTED[q["id"]]["first_row"]
