"""TMDB client. All movie facts shown to users come from here, never from the AI."""
import logging

import requests

log = logging.getLogger(__name__)
BASE = "https://api.themoviedb.org/3"
IMG_BASE = "https://image.tmdb.org/t/p/w500"


class TMDBError(RuntimeError):
    pass


class TMDBService:
    def __init__(self, api_key: str, timeout: int = 15):
        if not api_key:
            raise TMDBError("TMDB_API_KEY is not configured.")
        self.timeout = timeout
        self._session = requests.Session()
        self._params = {}
        if api_key.startswith("eyJ"):  # v4 read-access token
            self._session.headers["Authorization"] = f"Bearer {api_key}"
        else:
            self._params["api_key"] = api_key
        self._languages: dict[str, str] | None = None

    def _get(self, path: str, **params) -> dict:
        try:
            r = self._session.get(f"{BASE}{path}", params={**self._params, **params},
                                  timeout=self.timeout)
        except requests.RequestException as exc:
            log.error("TMDB request failed: %s", type(exc).__name__)
            raise TMDBError("Could not reach TMDB.") from exc
        if r.status_code != 200:
            log.error("TMDB HTTP %s on %s", r.status_code, path)
            raise TMDBError(f"TMDB returned HTTP {r.status_code}.")
        return r.json()

    def _language_name(self, code: str | None) -> str | None:
        if not code:
            return None
        if self._languages is None:
            try:
                data = self._get("/configuration/languages")
                self._languages = {d["iso_639_1"]: d.get("english_name") or d.get("name")
                                   for d in data}
            except TMDBError:
                self._languages = {}
        return self._languages.get(code, code)

    def search_movie(self, title: str, year: int | None = None) -> list[dict]:
        params = {"query": title[:200], "include_adult": "false"}
        if year:
            params["year"] = year
        return self._get("/search/movie", **params).get("results", [])

    def get_movie_details(self, movie_id: int) -> dict:
        d = self._get(f"/movie/{int(movie_id)}", append_to_response="credits,videos")
        cast = [c["name"] for c in d.get("credits", {}).get("cast", [])[:6]]
        trailer = next(
            (f"https://www.youtube.com/watch?v={v['key']}" for v in d.get("videos", {}).get("results", [])
             if v.get("site") == "YouTube" and v.get("type") == "Trailer"), None)
        date = d.get("release_date") or ""
        return {
            "tmdb_id": d["id"],
            "title": d.get("title"),
            "original_title": d.get("original_title"),
            "year": int(date[:4]) if date[:4].isdigit() else None,
            "language": self._language_name(d.get("original_language")),
            "overview": d.get("overview") or "",
            "poster_path": d.get("poster_path"),
            "poster_url": f"{IMG_BASE}{d['poster_path']}" if d.get("poster_path") else None,
            "cast": cast,
            "trailer_url": trailer,
        }
