"""Score embedders against labels, and build the list of pairs to label by hand."""

from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import best_possible_recall, bootstrap_ci, ndcg_at_k, recall_at_k
from .search import rank

SHORTCUTS = ["yarn_color", "background"]


def read(data, split=None):
    data = Path(data)
    patterns = pd.read_csv(data / "patterns.csv", dtype={"id": str})
    queries = pd.read_csv(data / "queries.csv", dtype={"id": str})
    if split:
        queries = queries[queries["split"] == split].reset_index(drop=True)
    if queries.empty:
        raise SystemExit(f"No queries found for split {split!r}")
    return patterns, queries


def _paths(data, frame):
    return [Path(data) / p for p in frame["image"]]


def evaluate(data, names, split="dev", k=10, min_grade=3):
    """Return one row of metrics per embedder."""
    patterns, queries = read(data, split)
    labels = pd.read_csv(Path(data) / "labels.csv", dtype={"query_id": str, "pattern_id": str})
    if labels["grade"].isna().any():
        raise SystemExit(f"{labels['grade'].isna().sum()} rows in labels.csv have no grade yet")
    grades = {q: dict(zip(g["pattern_id"], g["grade"])) for q, g in labels.groupby("query_id")}
    grades = [grades.get(q, {}) for q in queries["id"]]
    ids = patterns["id"].to_numpy()
    rows = []
    for name in names:
        index, _ = rank(name, _paths(data, queries), _paths(data, patterns), k)
        recall = [recall_at_k(ids[r], g, k, min_grade) for r, g in zip(index, grades)]
        ndcg = [ndcg_at_k(ids[r], g, k) for r, g in zip(index, grades)]
        row = {"model": name}
        for metric, values in ((f"recall@{k}", recall), (f"ndcg@{k}", ndcg)):
            low, high = bootstrap_ci(values)
            row[metric] = np.nanmean(values)
            row[f"{metric} 95% CI"] = f"{low:.3f}-{high:.3f}"
        for column in SHORTCUTS:
            if column in patterns and column in queries:
                same = patterns[column].to_numpy()[index] == queries[column].to_numpy()[:, None]
                row[f"same {column}"] = same.mean()
        rows.append(row)
    ceiling = np.nanmean([best_possible_recall(g, k, min_grade) for g in grades])
    scored = sum(any(v >= min_grade for v in g.values()) for g in grades)
    return pd.DataFrame(rows), ceiling, scored


def pool(data, names, k=10, seed=0):
    """Top-k from every model, merged and shuffled, with a blank grade to fill in.

    Shuffled and without model names so the labeller can't favour one of them.
    """
    patterns, queries = read(data)
    pairs = set()
    for name in names:
        index, _ = rank(name, _paths(data, queries), _paths(data, patterns), k)
        pairs |= {(q, int(p)) for q, row in enumerate(index) for p in row}
    out = pd.DataFrame([{
        "query_id": queries["id"][q], "pattern_id": patterns["id"][p], "grade": "",
        "query_image": queries["image"][q], "pattern_image": patterns["image"][p],
    } for q, p in sorted(pairs)])
    return out.sample(frac=1, random_state=seed).sort_values("query_id", kind="stable")
