# Comment Explorer

Query about 100,000 online comments on brand videos with SQL, in your browser. The database ([DuckDB-WASM](https://duckdb.org/docs/stable/clients/wasm/overview)) runs on the page itself, so there's nothing to install and no server.

**Live page:** https://samuelwbertram.github.io/comment-explorer/

> **All data in this repo is synthetic.** The brands, videos and comments are made up by [`generate_data.py`](generate_data.py). The tool copies the structure of a real research dataset I work with (comments on S&P 100 brand videos, scored for sentiment, with replies that call a comment AI-written), but none of that data is here.

![Overview tab](docs/screenshot-overview.png)

## What you can do

- **Overview:** four headline charts from the data.
- **SQL:** write any query, or start from seven ready-made ones. Results come back as a table and, where it fits, a chart. Download any result as CSV.
- **Data dictionary:** every table and column.

## The question the data is built around

When someone replies to a comment calling it AI-written (an "AI call-out"), which comments draw those replies? The generator builds in four patterns, so the starter queries have something to find:

| Pattern built into the data | Starter query that finds it |
| --- | --- |
| Negative comments about a brand draw more call-outs than positive ones | Which comments draw AI call-outs? |
| Call-outs become more common every year | Call-outs over time |
| Gaming and Tech brands, and brand-owned channels, draw the most | Call-out rate by brand · Category × channel type |
| Called-out comments are more visible (more likes) | Are called-out comments more visible? |

| Finding (synthetic data) | Value |
| --- | --- |
| Negative comments called out | 14.1% |
| Positive comments called out | 4.1% |
| Call-outs as a share of all comments, 2023 → 2026 | 4.5% → 11.5% |
| Average likes, called-out vs not | 8.5 vs 4.6 |

## Tables

| Table | Rows | Key columns |
| --- | --- | --- |
| `brands` | 12 | `brand_id`, `brand`, `category` |
| `videos` | 1,500 | `video_id`, `brand_id`, `channel_type`, `published_at`, `views` |
| `comments` | 108,339 | `comment_id`, `video_id`, `parent_comment_id`, `posted_at`, `text`, `sentiment_score`, `sentiment_label`, `is_ai_callout`, `likes` |

A call-out is a row in `comments` with `is_ai_callout = true`. Its `parent_comment_id` points at the comment it calls AI-written. Example: the share of negative top-level comments that got called out.

```sql
SELECT ROUND(100.0 * AVG(CASE WHEN r.parent_comment_id IS NOT NULL THEN 1 ELSE 0 END), 2) AS pct
FROM comments c
LEFT JOIN (SELECT DISTINCT parent_comment_id FROM comments WHERE is_ai_callout) r
  ON r.parent_comment_id = c.comment_id
WHERE c.parent_comment_id IS NULL AND c.sentiment_label = 'Negative';
```

## How it works

| File | What it does |
| --- | --- |
| [`generate_data.py`](generate_data.py) | Builds the three tables from a fixed seed and writes them to `data/` as gzipped CSV. Same seed, byte-identical files. |
| [`schema.sql`](schema.sql) | Loads the CSVs into DuckDB with fixed column types. The page and the tests both use it. |
| [`queries.json`](queries.json) | The starter queries. The page shows them, and the tests check each one's result. |
| [`index.html`](index.html) | The whole app: DuckDB-WASM, the query editor, Chart.js charts, CSV export. |
| [`tests/`](tests) | Checks the generator is reproducible, the built-in patterns hold, every call-out points at an earlier comment, and every starter query returns the expected numbers. Runs on every push. |

## Run it yourself

```bash
pip install -r requirements.txt
python generate_data.py     # rebuild data/ (optional: it's committed)
pytest -q                   # 13 tests
python -m http.server       # then open http://localhost:8000
```

To change the data on purpose, edit `generate_data.py`, rerun it, then rebuild the snapshot with `python tests/make_expected.py`.

## About

Built by [Sam Bertram](https://github.com/samuelwbertram), marketing researcher (PhD, Monash University) working on AI and consumer behaviour. MIT licence.
