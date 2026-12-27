import math

import numpy as np
import pandas as pd
import pytest

from knitsearch.cli import main
from knitsearch.evaluate import evaluate, pool
from knitsearch.metrics import best_possible_recall, ndcg_at_k, recall_at_k
from knitsearch.search import rank
from knitsearch.synthetic import generate, grade

GRADES = {"a": 3, "b": 3, "c": 1}


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("data")
    generate(out, n_patterns=120, n_queries=20)
    return out


def test_recall_counts_only_relevant():
    assert recall_at_k(["a", "c", "x"], GRADES, k=3) == 0.5
    assert recall_at_k(["x", "a"], GRADES, k=1) == 0
    assert math.isnan(recall_at_k(["a"], {"c": 1}))


def test_recall_ceiling():
    assert best_possible_recall(GRADES, k=1) == 0.5


def test_ndcg():
    assert ndcg_at_k(["a", "b", "c"], GRADES, k=3) == pytest.approx(1)
    # Worked by hand: (1/1 + 7/log2(3)) / (7/1 + 7/log2(3))
    expected = (1 + 7 / math.log2(3)) / (7 + 7 / math.log2(3))
    assert ndcg_at_k(["c", "a"], GRADES, k=2) == pytest.approx(expected)


def test_grade_ignores_colour():
    base = dict(texture="cable", garment="pullover", neckline="crew", length="regular")
    assert grade(base | {"yarn_color": "red"}, base | {"yarn_color": "blue"}) == 3
    assert grade(base, base | {"neckline": "v-neck"}) == 2
    assert grade(base, base | {"texture": "lace"}) == 0


@pytest.mark.parametrize("name", ["color", "edges"])
def test_photo_finds_itself(data, name):
    paths = [data / p for p in pd.read_csv(data / "patterns.csv")["image"]]
    index, scores = rank(name, [paths[7]], paths, k=3)
    assert index[0][0] == 7
    assert scores[0][0] == pytest.approx(1, abs=1e-4)


def test_evaluate_and_pool(data):
    table, ceiling, scored = evaluate(data, ["random", "edges"], split="test")
    assert scored == 10 and ceiling == 1
    ndcg = table.set_index("model")["ndcg@10"]
    assert ndcg["edges"] > ndcg["random"]
    pairs = pool(data, ["random", "edges"], k=5)
    assert not pairs.duplicated(["query_id", "pattern_id"]).any()
    assert "model" not in pairs


def test_cli_search(data, capsys, tmp_path):
    main(["search", str(data / "images/q0000.png"), "--data", str(data), "--sheet",
          str(tmp_path / "s.png")])
    assert len(capsys.readouterr().out.splitlines()) == 5
    assert (tmp_path / "s.png").exists()
