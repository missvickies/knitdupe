"""The pattern library: one SQLite file for facts, one folder for photos.

    library/library.db     sources, patterns, photos, instructions
    library/photos/        original photos, untouched, named by their contents

Each source records what its owner allows. Nothing is saved beyond that, and
taking a permission away deletes what it covered.
"""

import csv
import hashlib
import io
import shutil
import sqlite3
from pathlib import Path

from PIL import Image

PERMISSIONS = ("photos", "training", "instructions")
FACTS = ("title", "designer", "url", "level", "techniques", "texture", "garment", "neckline", "length")
SUFFIX = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
MARKER = ".knitdupe-export"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    evidence TEXT NOT NULL,
    may_photos INTEGER NOT NULL, may_training INTEGER NOT NULL, may_instructions INTEGER NOT NULL,
    updated TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS patterns (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    number TEXT NOT NULL,
    {", ".join(f"{f} TEXT NOT NULL DEFAULT ''" for f in FACTS)},
    UNIQUE (source_id, number)
);
CREATE TABLE IF NOT EXISTS photos (
    pattern_id INTEGER PRIMARY KEY REFERENCES patterns(id) ON DELETE CASCADE,
    path TEXT NOT NULL, sha256 TEXT NOT NULL,
    width INTEGER NOT NULL, height INTEGER NOT NULL, bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS instructions (
    pattern_id INTEGER PRIMARY KEY REFERENCES patterns(id) ON DELETE CASCADE,
    text TEXT NOT NULL
);
"""


class LibraryError(Exception):
    """A problem the person running the command can fix."""


class Library:
    def __init__(self, folder="library"):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / "library.db")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def _source(self, name):
        row = self.db.execute("SELECT * FROM sources WHERE name = ?", (name,)).fetchone()
        if not row:
            raise LibraryError(f'No source called "{name}". Add it first with: knitsearch source')
        return row

    def _sweep(self):
        """Delete photo files that no pattern uses any more."""
        used = {r["path"] for r in self.db.execute("SELECT path FROM photos")}
        for file in (self.folder / "photos").glob("*/*"):
            if file.relative_to(self.folder).as_posix() not in used:
                file.unlink()

    def set_source(self, name, evidence, allow):
        """Add a source or change its permissions. `evidence` says where permission came from."""
        if unknown := set(allow) - set(PERMISSIONS):
            raise LibraryError(f"Unknown permission: {', '.join(sorted(unknown))}")
        if not evidence.strip():
            raise LibraryError("Say where the permission came from, such as a licence link or an email date")
        if "training" in allow and "photos" not in allow:
            raise LibraryError("Training needs permission to store photos too")
        with self.db:
            self.db.execute(
                """INSERT INTO sources (name, evidence, may_photos, may_training, may_instructions)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (name) DO UPDATE SET evidence = excluded.evidence,
                       may_photos = excluded.may_photos, may_training = excluded.may_training,
                       may_instructions = excluded.may_instructions, updated = CURRENT_TIMESTAMP""",
                (name, evidence, *(p in allow for p in PERMISSIONS)))
            for table in ("photos", "instructions"):
                if table not in allow:
                    self.db.execute(
                        f"""DELETE FROM {table} WHERE pattern_id IN (SELECT p.id FROM patterns p
                            JOIN sources s ON s.id = p.source_id WHERE s.name = ?)""", (name,))
        self._sweep()

    def remove_source(self, name):
        """Delete a source with all its patterns, photos and instructions."""
        source = self._source(name)
        with self.db:
            self.db.execute("DELETE FROM sources WHERE id = ?", (source["id"],))
        self._sweep()

    def sources(self):
        return [dict(r) for r in self.db.execute(
            """SELECT s.name, s.evidence, s.may_photos, s.may_training, s.may_instructions,
                      COUNT(p.id) AS patterns, COUNT(f.pattern_id) AS photos, COUNT(i.pattern_id) AS instructions
               FROM sources s LEFT JOIN patterns p ON p.source_id = s.id
               LEFT JOIN photos f ON f.pattern_id = p.id LEFT JOIN instructions i ON i.pattern_id = p.id
               GROUP BY s.id ORDER BY s.name""")]

    def _save_photo(self, pattern_id, file):
        data = file.read_bytes()
        try:
            with Image.open(io.BytesIO(data), formats=list(SUFFIX)) as image:
                image.load()
                width, height, suffix = *image.size, SUFFIX[image.format]
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
            raise LibraryError(f"{file} isn't a photo we can read (JPG, PNG or WebP)") from e
        digest = hashlib.sha256(data).hexdigest()
        path = f"photos/{digest[:2]}/{digest}{suffix}"
        target = self.folder / path
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        self.db.execute("INSERT OR REPLACE INTO photos VALUES (?, ?, ?, ?, ?, ?)",
                        (pattern_id, path, digest, width, height, len(data)))

    def import_folder(self, folder, source_name):
        """Load patterns.csv and its photos. Importing again updates; a bad row saves nothing.

        Returns counts of what was saved, and what was skipped for lack of permission.
        """
        source, folder = self._source(source_name), Path(folder).resolve()
        if not (folder / "patterns.csv").exists():
            raise LibraryError(f"No patterns.csv in {folder}")
        with open(folder / "patterns.csv", newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        count = dict(patterns=0, photos=0, instructions=0, skipped_photos=0, skipped_instructions=0)
        seen = set()
        try:
            with self.db:
                for line, row in enumerate(rows, start=2):
                    row = {k: (v or "").strip() for k, v in row.items() if k}
                    number = row.get("id", "")
                    if not number or number in seen:
                        raise LibraryError(f"patterns.csv line {line}: the id is {'repeated' if number else 'missing'}")
                    seen.add(number)
                    facts = [row.get(f, "") for f in FACTS]
                    pattern_id = self.db.execute(
                        f"""INSERT INTO patterns (source_id, number, {", ".join(FACTS)})
                            VALUES ({", ".join("?" * (len(FACTS) + 2))})
                            ON CONFLICT (source_id, number) DO UPDATE SET
                            {", ".join(f"{f} = excluded.{f}" for f in FACTS)} RETURNING id""",
                        (source["id"], number, *facts)).fetchone()[0]
                    count["patterns"] += 1
                    if row.get("image"):
                        file = (folder / row["image"]).resolve()
                        if not file.is_relative_to(folder) or not file.is_file():
                            raise LibraryError(f"patterns.csv line {line}: no photo at {row['image']}")
                        if source["may_photos"]:
                            self._save_photo(pattern_id, file)
                            count["photos"] += 1
                        else:
                            count["skipped_photos"] += 1
                    if row.get("instructions"):
                        if source["may_instructions"]:
                            self.db.execute("INSERT OR REPLACE INTO instructions VALUES (?, ?)",
                                            (pattern_id, row["instructions"]))
                            count["instructions"] += 1
                        else:
                            count["skipped_instructions"] += 1
        finally:
            self._sweep()
        return count

    def export(self, out, training=False):
        """Write patterns with photos as a data folder that serve, site and eval can read.

        With `training`, only sources that allow training are included.
        """
        out = Path(out)
        if out.exists() and any(out.iterdir()) and not (out / MARKER).exists():
            raise LibraryError(f"{out} has other files in it, so it was left alone. Pick an empty folder")
        rows = self.db.execute(
            f"""SELECT p.*, s.name AS source, f.path FROM patterns p
                JOIN sources s ON s.id = p.source_id JOIN photos f ON f.pattern_id = p.id
                WHERE s.may_photos {"AND s.may_training" if training else ""} ORDER BY p.id""").fetchall()
        if not rows:
            raise LibraryError("Nothing to export: no patterns have photos we're allowed to use this way")
        shutil.rmtree(out, ignore_errors=True)
        (out / "images").mkdir(parents=True)
        (out / MARKER).touch()
        with open(out / "patterns.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "image", "source", "number", *FACTS])
            for r in rows:
                image = f"images/p{r['id']}{Path(r['path']).suffix}"
                shutil.copyfile(self.folder / r["path"], out / image)
                writer.writerow([f"p{r['id']}", image, r["source"], r["number"], *(r[c] for c in FACTS)])
        with open(out / "queries.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["id", "image", "split"])
        return len(rows)
