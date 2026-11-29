from extensions import db
from models import SearchHistory


def save_search(user_id, input_type, ref, res, status):
    movie = res.movie if res else None
    db.session.add(SearchHistory(
        user_id=user_id, input_type=input_type, input_reference=ref,
        movie_title=movie["title"] if movie else None,
        tmdb_movie_id=movie["tmdb_id"] if movie else None,
        poster_path=movie["poster_path"] if movie else None,
        confidence=res.confidence if res else None, status=status))
    db.session.commit()
