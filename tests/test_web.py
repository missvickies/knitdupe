import io
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from knitsearch.web.app import MAX_BYTES, Answers, create_app  # noqa: E402

DATA = Path(__file__).parent.parent / "sample_data"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(DATA, answers_db=tmp_path / "a.db"))


def png(size=(300, 400)):
    out = io.BytesIO()
    Image.new("RGB", size, "teal").save(out, "PNG")
    return out.getvalue()


def test_sample_search_explains_the_match(client):
    sample = client.get("/api/info").json()["sample"]["id"]
    matches = client.post(f"/api/search/sample/{sample}").json()["matches"]
    assert len(matches) == 6 and len({m["id"] for m in matches}) == 6
    assert matches[0]["title"] == "Cabled V-neck cardigan"
    assert all(d["same"] for d in matches[0]["details"])


def test_upload_returns_matches_without_made_up_details(client):
    body = client.post("/api/search", files={"photo": ("a.png", png())}).json()
    assert len(body["matches"]) == 6
    assert body["matches"][0]["details"] == []


@pytest.mark.parametrize("content, status", [
    (b"not a picture", 415), (b"", 415), (png()[:200], 415), (b"x" * (MAX_BYTES + 1), 413),
    (b"<svg xmlns='http://www.w3.org/2000/svg'/>", 415), (png((9000, 6000)), 413),
])
def test_bad_uploads_get_a_clear_error(client, content, status):
    response = client.post("/api/search", files={"photo": ("a.png", content)})
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)


def test_answers_are_saved_and_can_change(client, tmp_path):
    found = client.post("/api/search/sample/q000").json()
    answer = {"search_id": found["search_id"], "pattern_id": found["matches"][0]["id"], "liked": False}
    assert client.post("/api/answers", json=answer).status_code == 204
    assert client.post("/api/answers", json=answer | {"liked": True}).status_code == 204
    table = Answers(tmp_path / "a.db").table()
    assert table[["query", "pattern_id", "liked"]].values.tolist() == [["q000", answer["pattern_id"], 1]]
    assert client.post("/api/answers", json=answer | {"search_id": "nope"}).status_code == 404
    assert client.post("/api/answers", json=answer | {"pattern_id": "nope"}).status_code == 404


def test_photos_are_kept_only_when_asked(tmp_path):
    folder = tmp_path / "uploads"
    client = TestClient(create_app(DATA, answers_db=tmp_path / "a.db", keep_photos=folder))
    assert client.get("/api/info").json()["keeps_photos"] is True
    client.post("/api/search", files={"photo": ("../../evil.png", png())})
    assert [p.suffix for p in folder.iterdir()] == [".png"]


def test_images_and_pages(client):
    assert client.get("/images/p000").headers["content-type"] == "image/webp"
    assert client.get("/images/..%2Fpatterns.csv").status_code == 404
    assert "KnitDupe" in client.get("/").text
