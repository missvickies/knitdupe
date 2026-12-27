"""Build KnitDupe as a static site: the search runs in the visitor's browser."""

import json
import shutil
from pathlib import Path

import numpy as np

from ..embed import edges, normalize
from .app import DETAILS, STATIC, card, read_catalog


def export_site(data, out, k=6):
    """Write the pages, images, catalog.json and vectors.bin to `out`, replacing what's there."""
    data, out = Path(data), Path(out)
    if out.exists() and any(out.iterdir()) and not (out / "catalog.json").exists():
        raise SystemExit(f"{out} isn't empty and isn't a KnitDupe site, so it was left alone")
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(STATIC, out)
    (out / "images").mkdir()

    page = (out / "index.html").read_text(encoding="utf-8")
    page = page.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="knitdupe-site" content="static">', 1)
    (out / "index.html").write_text(page, encoding="utf-8")

    patterns, queries = read_catalog(data)

    def image(item):
        name = f"images/{item['id']}{Path(item['image']).suffix}"
        shutil.copyfile(data / item["image"], out / name)
        return name

    def details(item):
        return {key: item.get(key, "").capitalize() for key in DETAILS}

    first = queries[0] if queries else None
    catalog = {
        "k": k, "labels": list(DETAILS.items()),
        "info": {
            "sample": first and {"id": first["id"], "image": image(first), "details": details(first)},
            "placeholder": not any(p.get("url") for p in patterns), "keeps_photos": False,
        },
        "patterns": [{"card": card(p) | {"image": image(p)}, "details": details(p)} for p in patterns],
    }
    (out / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    vectors = normalize(edges([data / p["image"] for p in patterns]))
    (out / "vectors.bin").write_bytes(np.asarray(vectors, dtype="<f4").tobytes())
    return len(patterns)
