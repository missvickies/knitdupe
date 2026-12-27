import csv
from pathlib import Path

import pytest
from PIL import Image

from knitsearch.cli import main
from knitsearch.library import Library, LibraryError

DATA = Path(__file__).parent.parent / "sample_data"
ALL = ("photos", "training", "instructions")


@pytest.fixture
def library(tmp_path):
    lib = Library(tmp_path / "library")
    yield lib
    lib.close()


def folder(path, rows):
    """Write a patterns.csv, drawing a small photo for each `image`."""
    path.mkdir(exist_ok=True)
    for i, row in enumerate(rows):
        if row.get("image", "").endswith(".png"):
            Image.new("RGB", (20 + i, 30), row.get("title") or "red").save(path / row["image"])
    with open(path / "patterns.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, ["id", "image", "title", "instructions"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def files(library):
    return [f for f in (library.folder / "photos").glob("*/*")]


ONE = [{"id": "1", "image": "a.png", "title": "blue", "instructions": "k2, p2"}]


def test_saves_only_what_the_source_allows(library, tmp_path):
    data = folder(tmp_path / "in", ONE)
    library.set_source("Strict", "terms page", [])
    count = library.import_folder(data, "Strict")
    assert (count["patterns"], count["skipped_photos"], count["skipped_instructions"]) == (1, 1, 1)
    assert files(library) == []
    assert library.db.execute("SELECT COUNT(*) FROM instructions").fetchone()[0] == 0


def test_photos_are_stored_byte_for_byte(library, tmp_path):
    data = folder(tmp_path / "in", ONE)
    library.set_source("Mine", "my own", ALL)
    library.import_folder(data, "Mine")
    assert [f.read_bytes() for f in files(library)] == [(data / "a.png").read_bytes()]


def test_importing_again_updates_instead_of_duplicating(library, tmp_path):
    library.set_source("Mine", "my own", ALL)
    library.import_folder(folder(tmp_path / "in", ONE), "Mine")
    library.import_folder(folder(tmp_path / "in", [ONE[0] | {"title": "green"}]), "Mine")
    assert [r["title"] for r in library.db.execute("SELECT title FROM patterns")] == ["green"]
    assert len(files(library)) == 1  # the replaced photo is gone


def test_withdrawing_permission_deletes_what_it_covered(library, tmp_path):
    data = folder(tmp_path / "in", ONE)
    for name in ("A", "B"):
        library.set_source(name, "email", ALL)
        library.import_folder(data, name)
    library.set_source("A", "withdrawn", [])
    assert [(s["patterns"], s["photos"], s["instructions"]) for s in library.sources()] == [(1, 0, 0), (1, 1, 1)]
    assert len(files(library)) == 1  # B still uses the same photo
    library.remove_source("B")
    assert files(library) == [] and len(library.sources()) == 1


@pytest.mark.parametrize("bad", [
    {"id": "1"}, {"id": ""}, {"id": "2", "image": "missing.jpg"}, {"id": "2", "image": "../secret.png"},
    {"id": "2", "image": "patterns.csv"},
])
def test_a_bad_row_saves_nothing(library, tmp_path, bad):
    Image.new("RGB", (5, 5)).save(tmp_path / "secret.png")
    library.set_source("Mine", "my own", ALL)
    rows = ONE + [{"image": "", "title": "", "instructions": ""} | bad]
    if bad.get("image") == "../secret.png":
        data = folder(tmp_path / "in", ONE)
        with open(data / "patterns.csv", "a") as f:
            f.write("2,../secret.png,,\n")
    else:
        data = folder(tmp_path / "in", rows)
    with pytest.raises(LibraryError):
        library.import_folder(data, "Mine")
    assert library.sources()[0]["patterns"] == 0 and files(library) == []


def test_source_rules(library):
    with pytest.raises(LibraryError):
        library.set_source("A", " ", ["photos"])
    with pytest.raises(LibraryError):
        library.set_source("A", "email", ["training"])
    with pytest.raises(LibraryError):
        library.import_folder(DATA, "Nobody")


def test_training_export_leaves_out_other_sources(library, tmp_path):
    data = folder(tmp_path / "in", ONE)
    library.set_source("Show only", "email", ["photos"])
    library.import_folder(data, "Show only")
    assert library.export(tmp_path / "out") == 1
    with pytest.raises(LibraryError):
        library.export(tmp_path / "train", training=True)
    with pytest.raises(LibraryError):
        library.export(data)  # never overwrites a folder it didn't make
    assert (data / "patterns.csv").exists()


def test_sample_sweaters_go_all_the_way_to_the_app(tmp_path, capsys):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from knitsearch.web.app import create_app
    lib, out = ["--library", str(tmp_path / "lib")], str(tmp_path / "out")
    main(["source", "Sample", "--evidence", "drawn here", "--allow", *ALL, *lib])
    main(["import", str(DATA), "--source", "Sample", *lib])
    main(["export", out, *lib])
    main(["library", *lib])
    assert "40 patterns, 40 photos" in capsys.readouterr().out
    client = TestClient(create_app(out, answers_db=tmp_path / "a.db"))
    photo = (DATA / "images/q000.webp").read_bytes()
    best = client.post("/api/search", files={"photo": ("q.webp", photo)}).json()["matches"][0]
    assert best["title"] == "Cabled V-neck cardigan" and best["source"] == "Sample"
    assert client.get("/" + best["image"]).status_code == 200
    assert client.get("/api/info").json()["sample"] is None
