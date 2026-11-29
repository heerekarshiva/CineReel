import io

import pytest
from PIL import Image

from services.image_utils import InvalidInputError, prepare_image
from services.movie_identifier import MovieIdentifier

MOVIE = {"tmdb_id": 1, "title": "Inception", "original_title": "Inception", "year": 2010,
         "language": "English", "overview": "A thief enters dreams.", "poster_path": "/p.jpg",
         "poster_url": "x", "cast": ["Leonardo DiCaprio"], "trailer_url": None}


class FakeTMDB:  # test double for the network client
    def search_movie(self, title, year=None):
        return [{"id": 1}] if title == "Inception" else []

    def get_movie_details(self, i):
        return MOVIE


class FakeAI:
    def __init__(self, verdict, guesses=None):
        self.verdict, self.guesses = verdict, guesses or [{"title": "Inception", "year": 2010}]

    def extract_clues(self, images, dialogue):
        return {"guesses": self.guesses}

    def verify(self, clues, candidates):
        return self.verdict


def png_bytes(fmt="PNG"):
    b = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(b, format=fmt)
    return b.getvalue()


def test_identified():
    r = MovieIdentifier(FakeAI({"best_tmdb_id": 1, "confidence": 0.9}), FakeTMDB()).identify([b"x"])
    assert r.status == "identified" and r.movie["title"] == "Inception"


def test_low_confidence_is_uncertain():
    r = MovieIdentifier(FakeAI({"best_tmdb_id": 1, "confidence": 0.2}), FakeTMDB()).identify([b"x"])
    assert r.status == "uncertain" and r.movie is None


def test_hallucinated_id_is_rejected():
    r = MovieIdentifier(FakeAI({"best_tmdb_id": 999, "confidence": 0.95}), FakeTMDB()).identify([b"x"])
    assert r.status == "uncertain"


def test_no_candidates_is_uncertain():
    r = MovieIdentifier(FakeAI({}, guesses=[{"title": "Nope"}]), FakeTMDB()).identify([b"x"])
    assert r.status == "uncertain"


def test_empty_input_rejected():
    with pytest.raises(InvalidInputError):
        MovieIdentifier(FakeAI({}), FakeTMDB()).identify([], "  ")


def test_prepare_image_accepts_real_images():
    assert prepare_image(png_bytes(), 1_000_000)[:2] == b"\xff\xd8"


@pytest.mark.parametrize("bad", [b"", b"not an image", b"GIF89a" + b"0" * 50, b"<svg></svg>"])
def test_prepare_image_rejects_bad_input(bad):
    with pytest.raises(InvalidInputError):
        prepare_image(bad, 1_000_000)


def test_api_invalid_upload_does_not_consume_search(client):
    h = {"X-Admin-Key": "test-admin"}
    r = client.post("/api/identify", headers=h,
                    data={"sender_id": "z", "image": (io.BytesIO(b"junk"), "a.png")})
    assert r.status_code == 400
    assert client.get("/api/usage/z", headers=h).json["used"] == 0


def test_api_requires_admin_key(client):
    assert client.get("/api/usage/z").status_code == 401
