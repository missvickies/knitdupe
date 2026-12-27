"""Exact cosine search. Fast enough for tens of thousands of patterns."""

import numpy as np
from sklearn.neighbors import NearestNeighbors

from .embed import EMBEDDERS, normalize


def rank(name, query_paths, pattern_paths, k):
    """Return (indices, scores), best first, for each query."""
    # Embed together so every embedder sees one call and one fixed random state.
    vectors = normalize(EMBEDDERS[name](list(query_paths) + list(pattern_paths)))
    q, p = vectors[:len(query_paths)], vectors[len(query_paths):]
    distance, index = NearestNeighbors(metric="cosine", algorithm="brute").fit(p).kneighbors(
        q, n_neighbors=min(k, len(p)))
    return index, 1 - np.asarray(distance)
