"""KnitDupe server: upload a photo, get similar patterns, save yes/no answers."""

import io
import logging
import sqlite3
import uuid
import warnings
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from ..embed import EMBEDDERS, normalize

STATIC = Path(__file__).parent / "static"
MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 50_000_000
FORMATS = ["JPEG", "PNG", "WEBP", "GIF"]
# Details compared under "Why it matched", when both sides are known.
DETAILS = {"texture": "Stitch texture", "garment": "Garment", "neckline": "Neckline", "length": "Length"}

log = logging.getLogger("knitdupe")


class Answer(BaseModel):
    search_id: str
    pattern_id: str
    liked: bool


class Answers:
    """Searches and yes/no answers, in one SQLite file."""

    def __init__(self, path):
        self.path = str(path)
        with closing(self._open()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS searches (
                id TEXT PRIMARY KEY, query TEXT NOT NULL, model TEXT NOT NULL,
                created TEXT DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE TABLE IF NOT EXISTS answers (
                search_id TEXT NOT NULL REFERENCES searches(id), pattern_id TEXT NOT NULL,
                liked INTEGER NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (search_id, pattern_id))""")

    def _open(self):
        return sqlite3.connect(self.path, timeout=10)

    def add_search(self, search_id, query, model):
        with closing(self._open()) as db, db:
            db.execute("INSERT INTO searches (id, query, model) VALUES (?, ?, ?)", (search_id, query, model))

    def add(self, answer):
        """Save one answer; a later answer for the same pair replaces it."""
        with closing(self._open()) as db, db:
            if not db.execute("SELECT 1 FROM searches WHERE id = ?", (answer.search_id,)).fetchone():
                return False
            db.execute("INSERT OR REPLACE INTO answers (search_id, pattern_id, liked) VALUES (?, ?, ?)",
                       (answer.search_id, answer.pattern_id, int(answer.liked)))
        return True

    def table(self):
        with closing(self._open()) as db:
            return pd.read_sql_query("""SELECT s.query, a.pattern_id, a.liked, s.model, a.created
                FROM answers a JOIN searches s ON s.id = a.search_id ORDER BY a.created""", db)


def read_image(data):
    """Check that an upload is a picture we can handle. Raises HTTPException if not."""
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "That photo is over 12 MB. Try a smaller one.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data), formats=FORMATS)
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(413, "That photo has too many pixels. Try a smaller one.")
            image.load()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(415, "We couldn’t open that file. Use a JPG, PNG or WebP photo.") from None
    return image


def card(pattern, query=None):
    """What the results screen shows for one pattern."""
    details = [
        {"label": label, "value": pattern[key].capitalize(), "yours": query[key].capitalize(),
         "same": pattern[key] == query[key]}
        for key, label in DETAILS.items() if query and query.get(key) and pattern.get(key)
    ]
    url = pattern.get("url", "")
    return {
        "id": pattern["id"], "title": pattern.get("title") or pattern["id"],
        "image": f"images/{pattern['id']}", "designer": pattern.get("designer", ""),
        "source": pattern.get("source", ""), "level": pattern.get("level", ""),
        "techniques": [t for t in pattern.get("techniques", "").split("|") if t],
        "url": url if url.startswith(("https://", "http://")) else "", "details": details,
    }


def read_catalog(data):
    """Return (patterns, queries) as lists of dicts."""
    return [pd.read_csv(Path(data) / f"{name}.csv", dtype=str, keep_default_na=False).to_dict("records")
            for name in ("patterns", "queries")]


def create_app(data="sample_data", model="edges", answers_db="answers.db", keep_photos=None, k=6):
    """Build the app. `keep_photos` is a folder to store uploads in; by default none are kept."""
    data = Path(data)
    patterns, queries = read_catalog(data)
    by_id = {p["id"]: p for p in patterns}
    samples = {q["id"]: q for q in queries}
    embed = EMBEDDERS[model]
    log.info("Embedding %d patterns with %s", len(patterns), model)
    vectors = normalize(embed([data / p["image"] for p in patterns]))
    answers = Answers(answers_db)
    if keep_photos:
        keep_photos = Path(keep_photos)
        keep_photos.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="KnitDupe")

    def search(source, query_name, query=None):
        vector = normalize(embed([source]))[0]
        best = np.argsort(-(vectors @ vector), kind="stable")[:k]
        search_id = uuid.uuid4().hex
        answers.add_search(search_id, query_name, model)
        return {"search_id": search_id, "matches": [card(patterns[i], query) for i in best]}

    @app.get("/api/info")
    def info():
        first = queries[0] if queries else None
        return {
            "sample": first and {"id": first["id"], "image": f"images/{first['id']}"},
            "placeholder": not any(p.get("url") for p in patterns), "keeps_photos": bool(keep_photos),
        }

    @app.post("/api/search")
    def search_photo(photo: UploadFile):
        raw = photo.file.read(MAX_BYTES + 1)
        image = read_image(raw)
        name = "upload"
        if keep_photos:
            name = f"{uuid.uuid4().hex}.{image.format.lower()}"
            (keep_photos / name).write_bytes(raw)
        return search(io.BytesIO(raw), name)

    @app.post("/api/search/sample/{query_id}")
    def search_sample(query_id: str):
        if query_id not in samples:
            raise HTTPException(404, "No such sample photo.")
        return search(data / samples[query_id]["image"], query_id, samples[query_id])

    @app.post("/api/answers", status_code=204)
    def save_answer(answer: Answer):
        if answer.pattern_id not in by_id:
            raise HTTPException(404, "No such pattern.")
        if not answers.add(answer):
            raise HTTPException(404, "No such search.")

    @app.get("/images/{item_id}")
    def image(item_id: str):
        # Looked up by id, so a request can never name a file path.
        item = by_id.get(item_id) or samples.get(item_id)
        if not item:
            raise HTTPException(404, "No such image.")
        return FileResponse(data / item["image"], headers={"Cache-Control": "max-age=3600"})

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
