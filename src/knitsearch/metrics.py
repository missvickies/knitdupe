"""Ranking metrics. `grades` maps pattern id to a 0-3 label; missing means 0."""

import numpy as np


def recall_at_k(ranked, grades, k=10, min_grade=3):
    """Share of all relevant patterns that appear in the top k."""
    relevant = {p for p, g in grades.items() if g >= min_grade}
    if not relevant:
        return float("nan")
    return len(relevant & set(ranked[:k])) / len(relevant)


def best_possible_recall(grades, k=10, min_grade=3):
    """Below 1 when a query has more than k relevant patterns."""
    n = sum(g >= min_grade for g in grades.values())
    return min(k, n) / n if n else float("nan")


def ndcg_at_k(ranked, grades, k=10):
    """Rewards putting the best matches first. 1.0 is a perfect order."""
    def dcg(values):
        return sum((2.0 ** g - 1) / np.log2(i + 2) for i, g in enumerate(values))
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    return dcg([grades.get(p, 0) for p in ranked[:k]]) / ideal if ideal else float("nan")


def bootstrap_ci(values, n=2000, seed=0):
    """95% interval for the mean, resampling queries."""
    v = np.asarray(values, float)
    v = v[~np.isnan(v)]
    if not len(v):
        return float("nan"), float("nan")
    means = np.random.default_rng(seed).choice(v, (n, len(v))).mean(axis=1)
    return tuple(np.percentile(means, [2.5, 97.5]))
