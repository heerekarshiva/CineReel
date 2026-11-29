"""Channel-agnostic identification engine.

Takes already-validated JPEG frames and/or dialogue text. Knows nothing about
Instagram, Flask or the database, so Phase 3 (video frames) and Phase 5
(Instagram) plug in without changes.
"""
import logging
from dataclasses import dataclass, field

from services.image_utils import InvalidInputError

log = logging.getLogger(__name__)

CONFIDENCE_THRESHOLD = 0.5
MAX_GUESSES = 5
MAX_CANDIDATES = 4


@dataclass
class IdentificationResult:
    status: str  # "identified" | "uncertain"
    confidence: float = 0.0
    movie: dict | None = None
    reasoning: str = ""
    candidates: list[dict] = field(default_factory=list)


class MovieIdentifier:
    def __init__(self, provider, tmdb):
        self.provider = provider
        self.tmdb = tmdb

    def identify(self, images: list[bytes], dialogue: str | None = None) -> IdentificationResult:
        dialogue = (dialogue or "").strip()[:1000] or None
        if not images and not dialogue:
            raise InvalidInputError("Provide at least one image or some dialogue.")

        clues = self.provider.extract_clues(images, dialogue)
        candidates = self._gather_candidates(clues)
        if not candidates:
            return IdentificationResult("uncertain", reasoning="No matching titles found in TMDB.")

        verdict = self.provider.verify(clues, [self._for_prompt(c) for c in candidates])
        by_id = {c["tmdb_id"]: c for c in candidates}
        best = by_id.get(verdict.get("best_tmdb_id"))  # ignores IDs the AI invented
        try:
            confidence = min(max(float(verdict.get("confidence", 0)), 0.0), 1.0)
        except (TypeError, ValueError):
            confidence = 0.0
        reasoning = str(verdict.get("reasoning", ""))[:500]

        if best is None or confidence < CONFIDENCE_THRESHOLD:
            return IdentificationResult("uncertain", confidence if best else 0.0,
                                        None, reasoning, candidates)
        return IdentificationResult("identified", confidence, best, reasoning, candidates)

    def _gather_candidates(self, clues: dict) -> list[dict]:
        ids: list[int] = []
        for g in (clues.get("guesses") or [])[:MAX_GUESSES]:
            if not isinstance(g, dict) or not isinstance(g.get("title"), str):
                continue
            year = g.get("year") if isinstance(g.get("year"), int) else None
            for hit in self.tmdb.search_movie(g["title"], year)[:2]:
                if hit["id"] not in ids:
                    ids.append(hit["id"])
        return [self.tmdb.get_movie_details(i) for i in ids[:MAX_CANDIDATES]]

    @staticmethod
    def _for_prompt(c: dict) -> dict:
        return {"tmdb_id": c["tmdb_id"], "title": c["title"], "year": c["year"],
                "language": c["language"], "cast": c["cast"], "overview": c["overview"][:400]}
