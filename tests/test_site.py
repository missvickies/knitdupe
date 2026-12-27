import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("fastapi")
from knitsearch.embed import edges, normalize  # noqa: E402
from knitsearch.web.app import STATIC  # noqa: E402
from knitsearch.web.export import export_site  # noqa: E402

DATA = Path(__file__).parent.parent / "sample_data"


def test_site_has_everything_the_page_loads(tmp_path):
    assert export_site(DATA, tmp_path / "site") == 40
    site = tmp_path / "site"
    catalog = json.loads((site / "catalog.json").read_text(encoding="utf-8"))
    assert (site / "vectors.bin").stat().st_size == 40 * 14 * 14 * 8 * 4
    for path in [p["card"]["image"] for p in catalog["patterns"]] + [catalog["info"]["sample"]["image"]]:
        assert (site / path).exists()
    assert "knitdupe-site" in (site / "index.html").read_text(encoding="utf-8")


def test_export_refuses_to_replace_another_folder(tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(SystemExit):
        export_site(DATA, tmp_path)
    assert (tmp_path / "keep.txt").exists()


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
@pytest.mark.parametrize("size", [(360, 380), (900, 611), (150, 97), (224, 224)])
def test_browser_model_matches_python(tmp_path, size):
    picture = Image.open(DATA / "images/q005.webp").convert("RGB").resize(size)
    picture.save(tmp_path / "a.png")
    (tmp_path / "a.rgb").write_bytes(picture.tobytes())
    shutil.copy(STATIC / "edges.js", tmp_path / "edges.mjs")
    (tmp_path / "run.mjs").write_text(
        "import { edges } from './edges.mjs'; import { readFileSync } from 'fs';"
        f"console.log(JSON.stringify([...edges(readFileSync('a.rgb'), {size[0]}, {size[1]})]))")
    result = subprocess.run(["node", "run.mjs"], cwd=tmp_path, capture_output=True, text=True, check=True)
    ours = normalize(edges([tmp_path / "a.png"]))[0]
    assert np.dot(ours, np.array(json.loads(result.stdout))) > 0.9999
