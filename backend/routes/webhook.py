import hashlib
import hmac
import logging
from concurrent.futures import ThreadPoolExecutor

from flask import Blueprint, current_app, request

from extensions import limiter
from routes.api import build_identifier
from services import instagram_service
from services.message_handler import handle_messaging_event

log = logging.getLogger(__name__)
webhook_bp = Blueprint("webhook", __name__, url_prefix="/webhook")
_pool = ThreadPoolExecutor(max_workers=4)


def valid_signature(raw: bytes, header: str) -> bool:
    secret = current_app.config.get("META_APP_SECRET") or ""
    if not secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):])


@webhook_bp.get("/instagram")
@limiter.exempt
def verify():
    token = current_app.config.get("WEBHOOK_VERIFY_TOKEN") or ""
    given = request.args.get("hub.verify_token", "")
    if token and request.args.get("hub.mode") == "subscribe" and hmac.compare_digest(given, token):
        return request.args.get("hub.challenge", ""), 200, {"Content-Type": "text/plain"}
    return "Forbidden", 403


def _run(app, ev):
    with app.app_context():
        try:
            handle_messaging_event(ev, instagram_service.from_config(), build_identifier)
        except Exception:  # never crash the worker; details without secrets
            log.exception("Failed to handle Instagram event")


@webhook_bp.post("/instagram")
@limiter.exempt
def receive():
    if not valid_signature(request.get_data(), request.headers.get("X-Hub-Signature-256", "")):
        return "Invalid signature", 403
    payload = request.get_json(silent=True) or {}
    if payload.get("object") == "instagram":
        app = current_app._get_current_object()
        for entry in payload.get("entry", []):
            for ev in entry.get("messaging", []) or []:
                _pool.submit(_run, app, ev)
    return "ok", 200  # always ack fast so Meta doesn't retry
