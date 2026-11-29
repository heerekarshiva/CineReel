"""Phase 1/2 API. Dev endpoints are protected by ADMIN_API_KEY until the
dashboard auth arrives in Phase 7."""
import hashlib
import hmac
import logging
from functools import wraps

from flask import Blueprint, current_app, jsonify, request

from extensions import db, limiter
from models import SearchHistory
from services import history_service, messages, usage_service
from services.ai_provider import AIProviderError, get_provider
from services.image_utils import InvalidInputError, prepare_image
from services.movie_identifier import MovieIdentifier
from services.tmdb_service import TMDBError, TMDBService

log = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        expected = current_app.config["ADMIN_API_KEY"]
        given = request.headers.get("X-Admin-Key", "")
        if not expected or not hmac.compare_digest(given, expected):
            return jsonify(error="unauthorized"), 401
        return fn(*a, **kw)
    return wrapper


def build_identifier() -> MovieIdentifier:
    c = current_app.config
    return MovieIdentifier(get_provider(c["AI_PROVIDER"], c["AI_API_KEY"], c["AI_MODEL"]),
                           TMDBService(c["TMDB_API_KEY"]))


@api_bp.get("/health")
def health():
    return jsonify(status="ok")


@api_bp.get("/usage/<sender_id>")
@admin_required
def usage(sender_id):
    user = usage_service.get_or_create_user(sender_id)
    u = usage_service.get_usage(user)
    return jsonify(used=u.used, limit=u.limit, remaining=u.remaining,
                   resets_at=u.resets_at.isoformat(), plan=user.plan)


@api_bp.post("/identify")
@admin_required
@limiter.limit("20 per minute")
def identify():
    """multipart/form-data: sender_id, image (repeatable), dialogue (optional).
    Optional header Idempotency-Key makes retries free."""
    cfg = current_app.config
    sender_id = (request.form.get("sender_id") or "web-test")[:64]
    dialogue = request.form.get("dialogue")
    files = request.files.getlist("image")[: cfg["MAX_IMAGES_PER_REQUEST"]]

    # 1. Validate first: invalid input must never consume a search.
    try:
        images = [prepare_image(f.read(), cfg["MAX_IMAGE_BYTES"]) for f in files]
        if not images and not (dialogue or "").strip():
            raise InvalidInputError("Provide at least one image or some dialogue.")
    except InvalidInputError as exc:
        return jsonify(error=str(exc)), 400

    # 2. Reserve a search atomically.
    user = usage_service.get_or_create_user(sender_id)
    result = usage_service.consume_search(user, request.headers.get("Idempotency-Key"))
    if result.duplicate:
        return jsonify(status="duplicate", message="Already processed."), 200
    if not result.allowed:
        return jsonify(status="limit_reached", message=messages.LIMIT_REACHED,
                       used=result.used, limit=result.limit,
                       resets_at=result.resets_at.isoformat()), 429

    # 3. Identify.
    ref = "upload:" + hashlib.sha256(b"".join(images) or (dialogue or "").encode()).hexdigest()[:16]
    input_type = "image" if images else "text"
    try:
        res = build_identifier().identify(images, dialogue)
    except (AIProviderError, TMDBError) as exc:
        log.error("Identification failed: %s", exc)
        history_service.save_search(user.id, input_type, ref, None, "error")
        return jsonify(status="error", message="Identification service is unavailable. Please try again."), 502

    history_service.save_search(user.id, input_type, ref, res, res.status)
    body = {"status": res.status, "confidence": round(res.confidence, 2),
            "confidence_note": "Estimated confidence, not a calibrated probability.",
            "used": result.used, "limit": result.limit,
            "resets_at": result.resets_at.isoformat()}
    if res.status == "identified":
        body["movie"] = res.movie
        body["reply"] = messages.identified(res.movie, res.confidence)
    else:
        body["reply"] = messages.FAILED
    return jsonify(body)
