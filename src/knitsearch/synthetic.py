"""Placeholder sweater photos with known attributes, used until real data is cleared.

Style (texture, garment, neckline, length) decides what counts as similar.
Yarn colour and background are random, so a model that matches on them is
taking a shortcut. The benchmark measures that directly.
"""

from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

SIZE = 224
STYLE = {
    "texture": ["stockinette", "rib", "cable", "lace", "colorwork"],
    "garment": ["pullover", "cardigan"],
    "neckline": ["crew", "v-neck", "turtleneck"],
    "length": ["cropped", "regular"],
}
YARN = {
    "cream": (232, 221, 198), "red": (176, 52, 48), "green": (74, 112, 78),
    "blue": (62, 92, 146), "mustard": (206, 158, 52), "grey": (128, 130, 134),
}
BACKGROUND = {
    "white": (244, 244, 242), "wood": (168, 126, 88),
    "sage": (170, 186, 164), "dark": (58, 60, 68),
}


def _texture(kind, rng):
    """Return (brightness multiplier, contrast-yarn mask) for a square of fabric."""
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    x, y = x + rng.uniform(0, 40), y + rng.uniform(0, 40)
    scale = rng.uniform(0.85, 1.2)
    x, y = x / scale, y / scale
    stitch = 0.06 * np.sin(2 * np.pi * (y + np.abs(x % 6 - 3)) / 5)
    shade, contrast = 0.92 + stitch, np.zeros((SIZE, SIZE), bool)
    if kind == "rib":
        shade += 0.20 * np.sign(np.sin(2 * np.pi * x / 12))
    elif kind == "cable":
        u, phase = x % 36 - 18, 2 * np.pi * y / 40
        a, b = 7 * np.sin(phase), -7 * np.sin(phase)
        rope = np.maximum(np.exp(-((u - a) / 3) ** 2), np.exp(-((u - b) / 3) ** 2))
        shade += 0.30 * rope - 0.18
    elif kind == "lace":
        row = np.floor(y / 12)
        hole = ((x + 6 * (row % 2)) % 12 - 6) ** 2 + (y % 12 - 6) ** 2 < 8
        shade = np.where(hole, 0.45, shade)
    elif kind == "colorwork":
        contrast = (np.abs(x % 20 - 10) + np.abs(y % 20 - 10) < 6) | (y % 40 < 3)
    return shade, contrast


def _silhouette(item, rng):
    """Return (garment mask, drawing of seams) at the final image size."""
    k = 2
    mask = Image.new("L", (SIZE * k, SIZE * k))
    seams = Image.new("L", mask.size)
    d, s = ImageDraw.Draw(mask), ImageDraw.Draw(seams)
    cx, dy = 112 + rng.uniform(-8, 8), rng.uniform(-6, 6)
    hem = (150 if item["length"] == "cropped" else 196) + dy

    def poly(draw, points, fill=255):
        draw.polygon([((cx + px) * k, py * k) for px, py in points], fill=fill)

    top = 46 + dy
    poly(d, [(-24, top), (24, top), (50, top + 12), (46, hem), (-46, hem), (-50, top + 12)])
    for side in (-1, 1):
        poly(d, [(side * 40, top + 6), (side * 54, top + 14), (side * 88, top + 104),
                 (side * 68, top + 112), (side * 42, top + 44)])
    neck = item["neckline"]
    if neck == "crew":
        d.ellipse([(cx - 20) * k, (top - 14) * k, (cx + 20) * k, (top + 14) * k], fill=0)
    elif neck == "v-neck":
        poly(d, [(-22, top - 2), (22, top - 2), (0, top + 44)], fill=0)
    else:
        poly(d, [(-19, top - 20), (19, top - 20), (22, top + 4), (-22, top + 4)])
        s.line([((cx - 22) * k, (top + 4) * k), ((cx + 22) * k, (top + 4) * k)], fill=255, width=4)
    if item["garment"] == "cardigan":
        s.line([(cx * k, (top - 20) * k), (cx * k, hem * k)], fill=255, width=6)
        for by in np.arange(top + 52, hem - 6, 18):
            s.ellipse([(cx + 4) * k, by * k, (cx + 9) * k, (by + 5) * k], fill=255)
    small = lambda im: np.asarray(im.resize((SIZE, SIZE), Image.LANCZOS)) / 255.0
    return small(mask)[..., None], small(seams)[..., None]


def render(item, rng):
    """Draw one item as a PIL image."""
    yarn = np.array(YARN[item["yarn_color"]], float)
    shade, contrast = _texture(item["texture"], rng)
    other = np.array((245, 240, 230) if yarn.mean() < 150 else (70, 52, 48), float)
    fabric = np.where(contrast[..., None], other, yarn) * shade[..., None]
    mask, seams = _silhouette(item, rng)
    fabric *= 1 - 0.6 * seams
    image = mask * fabric + (1 - mask) * np.array(BACKGROUND[item["background"]], float)
    image = image * rng.uniform(0.88, 1.08) + rng.normal(0, 4, image.shape)
    return Image.fromarray(image.clip(0, 255).astype(np.uint8))


def grade(query, pattern):
    """0-3 similarity. Texture must match; each other style mismatch costs a point."""
    if query["texture"] != pattern["texture"]:
        return 0
    misses = sum(query[a] != pattern[a] for a in ("garment", "neckline", "length"))
    return 3 - misses


def _items(prefix, n, rng):
    styles = [dict(zip(STYLE, combo)) for combo in product(*STYLE.values())]
    order = np.concatenate([rng.permutation(len(styles)) for _ in range(n // len(styles) + 1)])
    for i, s in enumerate(order[:n]):
        yield {
            "id": f"{prefix}{i:04d}", "image": f"images/{prefix}{i:04d}.png", **styles[s],
            "yarn_color": str(rng.choice(list(YARN))),
            "background": str(rng.choice(list(BACKGROUND))),
        }


def generate(out, n_patterns=600, n_queries=120, seed=0):
    """Write patterns.csv, queries.csv, labels.csv and images/ to `out`."""
    out, rng = Path(out), np.random.default_rng(seed)
    (out / "images").mkdir(parents=True, exist_ok=True)
    patterns = list(_items("p", n_patterns, rng))
    queries = list(_items("q", n_queries, rng))
    for i, q in enumerate(queries):
        q["split"] = "dev" if i < n_queries // 2 else "test"
    for item in patterns + queries:
        render(item, rng).save(out / item["image"])
    labels = [
        {"query_id": q["id"], "pattern_id": p["id"], "grade": g}
        for q in queries for p in patterns if (g := grade(q, p)) > 0
    ]
    pd.DataFrame(patterns).to_csv(out / "patterns.csv", index=False)
    pd.DataFrame(queries).to_csv(out / "queries.csv", index=False)
    pd.DataFrame(labels).to_csv(out / "labels.csv", index=False)
