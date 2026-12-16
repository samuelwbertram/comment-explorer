"""Generate the synthetic comments dataset used by Comment Explorer.

Everything here is made up: the brands, videos, comments and people do not
exist. The script copies the *shape* of a real research dataset (comments on
brand videos, with sentiment scores, and replies that call the comment above
them AI-written) and builds a few known patterns into it, so the starter
queries have something real to find.

Run:  python generate_data.py
Writes: data/brands.csv.gz, data/videos.csv.gz, data/comments.csv.gz
The same SEED always gives byte-identical data.
"""

from __future__ import annotations

import gzip
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261216
N_VIDEOS = 1_500
N_COMMENTS = 100_000
START = pd.Timestamp("2023-01-01")
END = pd.Timestamp("2026-11-30")
OUT = Path(__file__).parent / "data"

BRANDS = [
    # name, category, baseline sentiment (made-up brands)
    ("Novaphone", "Tech", 0.10),
    ("Pixelpeak", "Tech", 0.05),
    ("Quantra Labs", "Tech", -0.05),
    ("Crumbly Co", "Food", 0.25),
    ("Harvest Bowl", "Food", 0.15),
    ("Threadline", "Fashion", 0.10),
    ("Velour & Vine", "Fashion", 0.20),
    ("Ridgeway Motors", "Auto", 0.00),
    ("Voltra EV", "Auto", -0.10),
    ("Arcfall Games", "Gaming", -0.15),
    ("Lumen Studios", "Gaming", 0.00),
    ("Brightbank", "Finance", -0.20),
]

# Extra log-odds of a call-out by category (Tech and Gaming highest).
CATEGORY_CALLOUT = {
    "Tech": 0.45, "Gaming": 0.60, "Finance": 0.15,
    "Auto": 0.00, "Fashion": -0.20, "Food": -0.35,
}
CHANNELS = ["Brand-owned", "Creator", "News"]
CHANNEL_P = [0.35, 0.50, 0.15]
CHANNEL_CALLOUT = {"Brand-owned": 0.30, "Creator": 0.0, "News": -0.25}

POSITIVE = [
    "Honestly love this, {b} nailed it",
    "Best thing {b} has put out in years",
    "This made my day, great work {b}",
    "Bought one last week and no regrets",
    "Really clear video, thanks for explaining",
]
NEUTRAL = [
    "Does anyone know when this comes out in Australia?",
    "How does this compare to last year's version?",
    "Watching this on my lunch break",
    "Interesting, not sure yet what I think",
    "What's the price going to be?",
]
NEGATIVE = [
    "Worst update {b} has done, rolling back",
    "Paid full price and it broke in a week",
    "{b} keeps ignoring what customers ask for",
    "This ad feels so fake",
    "Customer service never replied to me",
]
CALLOUT = [
    "This comment reads like ChatGPT wrote it",
    "Bot reply. Nobody talks like that",
    "Is this whole thread AI generated?",
    "Ignore the comment above, it's clearly AI",
    "Lol this reply is pure AI slop",
]


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def label_of(score: np.ndarray) -> np.ndarray:
    return np.select([score <= -0.2, score >= 0.2], ["Negative", "Positive"], "Neutral")


def build(seed: int = SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    brands = pd.DataFrame(BRANDS, columns=["brand", "category", "base_sentiment"])
    brands.insert(0, "brand_id", np.arange(1, len(brands) + 1, dtype=np.int32))

    # Videos: spread over the date range, each tied to a brand and channel type.
    days = (END - START).days
    videos = pd.DataFrame({
        "video_id": np.arange(1, N_VIDEOS + 1, dtype=np.int32),
        "brand_id": rng.integers(1, len(brands) + 1, N_VIDEOS).astype(np.int32),
        "channel_type": rng.choice(CHANNELS, N_VIDEOS, p=CHANNEL_P),
        "published_at": START + pd.to_timedelta(np.sort(rng.integers(0, days, N_VIDEOS)), unit="D"),
    })
    videos["views"] = np.round(rng.lognormal(10.5, 1.3, N_VIDEOS)).astype(np.int64)

    # Comments: more on bigger videos.
    weights = videos["views"].to_numpy(dtype=float) ** 0.6
    vid_idx = rng.choice(N_VIDEOS, N_COMMENTS, p=weights / weights.sum())
    v = videos.iloc[vid_idx].reset_index(drop=True)
    b = brands.set_index("brand_id").loc[v["brand_id"]].reset_index()

    lag_days = np.minimum(rng.exponential(4.0, N_COMMENTS), 60)
    posted = v["published_at"] + pd.to_timedelta(lag_days, unit="D")
    posted = posted.where(posted <= END, END).dt.floor("min")

    sentiment = np.clip(b["base_sentiment"].to_numpy() + rng.normal(0, 0.45, N_COMMENTS), -1, 1)
    label = label_of(sentiment)

    # Built-in patterns: whether a comment draws an AI call-out reply.
    #  - more likely when the comment is negative about the brand
    #  - rising over time (AI-written text became more common)
    #  - higher in Tech/Gaming and on brand-owned channels
    years = ((posted - START).dt.days / 365.25).to_numpy()
    logit = (
        -3.6
        - 1.3 * sentiment
        + 0.38 * years
        + b["category"].map(CATEGORY_CALLOUT).to_numpy()
        + v["channel_type"].map(CHANNEL_CALLOUT).to_numpy()
    )
    called_out = rng.random(N_COMMENTS) < sigmoid(logit)

    # Comments that get called out are more visible: more likes.
    likes = np.round(rng.lognormal(0.8 + 0.6 * called_out, 1.2)).astype(np.int32)

    pick = rng.integers(0, 5, N_COMMENTS)
    pools = {"Positive": POSITIVE, "Neutral": NEUTRAL, "Negative": NEGATIVE}
    top = pd.DataFrame({
        "video_id": v["video_id"].to_numpy(),
        "parent_comment_id": pd.array([pd.NA] * N_COMMENTS, dtype="Int32"),
        "posted_at": posted,
        "text": [pools[lab][k].format(b=br) for k, lab, br in zip(pick, label, b["brand"])],
        "sentiment_score": np.round(sentiment, 3),
        "sentiment_label": label,
        "is_ai_callout": False,
        "likes": likes,
    })
    top.insert(0, "comment_id", np.arange(1, N_COMMENTS + 1, dtype=np.int32))

    # One call-out reply under each called-out comment, a few hours later.
    parents = top[called_out].reset_index(drop=True)
    n_c = len(parents)
    c_sent = np.clip(rng.normal(-0.3, 0.25, n_c), -1, 1)
    c_posted = (parents["posted_at"] + pd.to_timedelta(rng.exponential(6.0, n_c), unit="h"))
    callouts = pd.DataFrame({
        "comment_id": np.arange(N_COMMENTS + 1, N_COMMENTS + n_c + 1, dtype=np.int32),
        "video_id": parents["video_id"].to_numpy(),
        "parent_comment_id": pd.array(parents["comment_id"].to_numpy(), dtype="Int32"),
        "posted_at": c_posted.where(c_posted <= END, END).dt.floor("min"),
        "text": [CALLOUT[k] for k in rng.integers(0, 5, n_c)],
        "sentiment_score": np.round(c_sent, 3),
        "sentiment_label": label_of(c_sent),
        "is_ai_callout": True,
        "likes": np.round(rng.lognormal(1.2, 1.1, n_c)).astype(np.int32),
    })

    comments = (
        pd.concat([top, callouts], ignore_index=True)
        .sort_values(["posted_at", "comment_id"], kind="stable")
        .reset_index(drop=True)
    )

    return {
        "brands": brands.drop(columns="base_sentiment"),
        "videos": videos,
        "comments": comments,
    }


def write(tables: dict[str, pd.DataFrame], out: Path = OUT) -> dict[str, str]:
    """Write each table as gzipped CSV (DuckDB reads these with no extensions)."""
    out.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, df in tables.items():
        csv = df.to_csv(index=False, date_format="%Y-%m-%d %H:%M:%S", lineterminator="\n").encode()
        # mtime=0 keeps the .gz byte-identical between runs.
        with open(out / f"{name}.csv.gz", "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(csv)
        hashes[name] = hashlib.sha256(csv).hexdigest()
    return hashes


if __name__ == "__main__":
    t = build()
    h = write(t)
    for name, df in t.items():
        print(f"{name}: {len(df):,} rows  sha256={h[name][:12]}")
