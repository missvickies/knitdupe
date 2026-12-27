"""Turn images into vectors. Each embedder maps a list of paths to an (n, d) array."""

import numpy as np
from PIL import Image, ImageOps


def load(path, size=224):
    """Open an image (path or file object) as RGB, upright, padded to a square."""
    image = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    # Transparent areas become white, like a product photo.
    image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert("RGB")
    return ImageOps.pad(image, (size, size), color=(255, 255, 255))


def normalize(x):
    x = np.asarray(x, dtype=np.float32)
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def random_vectors(paths):
    """Chance level. Any real model has to beat this."""
    return np.random.default_rng(0).normal(size=(len(paths), 64))


def color(paths):
    """Joint RGB histogram: what you get by matching on colour alone."""
    rows = []
    for p in paths:
        pixels = np.asarray(load(p)).reshape(-1, 3) // 64
        codes = pixels @ np.array([16, 4, 1])
        rows.append(np.sqrt(np.bincount(codes, minlength=64) / len(codes)))
    return np.array(rows)


def edges(paths, cells=14, bins=8):
    """Greyscale edge-direction histograms on a grid (a simple HOG)."""
    rows = []
    for p in paths:
        grey = np.asarray(load(p).convert("L"), dtype=float)
        gy, gx = np.gradient(grey)
        strength = np.hypot(gx, gy)
        angle = ((np.arctan2(gy, gx) % np.pi) / np.pi * bins).astype(int) % bins
        cell = np.arange(grey.shape[0]) * cells // grey.shape[0]
        code = (cell[:, None] * cells + cell[None, :]) * bins + angle
        hist = np.bincount(code.ravel(), strength.ravel(), cells * cells * bins)
        hist = hist.reshape(-1, bins)
        rows.append((hist / (np.linalg.norm(hist, axis=1, keepdims=True) + 50)).ravel())
    return np.array(rows)


def clip(paths, model="ViT-B-32", pretrained="laion2b_s34b_b79k", batch=32):
    """Off-the-shelf CLIP image encoder. Downloads weights on first use."""
    try:
        import open_clip
        import torch
    except ImportError as e:
        raise SystemExit('CLIP needs extra packages: pip install -e ".[clip]"') from e
    device = "cuda" if torch.cuda.is_available() else (
        "mps" if torch.backends.mps.is_available() else "cpu")
    net, _, preprocess = open_clip.create_model_and_transforms(model, pretrained=pretrained)
    net = net.to(device).eval()
    rows = []
    with torch.inference_mode():
        for i in range(0, len(paths), batch):
            x = torch.stack([preprocess(load(p)) for p in paths[i:i + batch]]).to(device)
            rows.append(net.encode_image(x).float().cpu().numpy())
    return np.concatenate(rows)


EMBEDDERS = {"random": random_vectors, "color": color, "edges": edges, "clip": clip}
