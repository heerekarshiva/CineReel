import hashlib
import hmac
import io
import json

from PIL import Image

from models import SearchHistory
from services import messages, usage_service
from services.image_utils import InvalidInputError
from services.instagram_service import InstagramService, MediaUnavailable
from services.message_handler import handle_messaging_event
from services.movie_identifier import IdentificationResult

MOVIE = {"tmdb_id": 1, "title": "Inception", "year": 2010, "language": "English",
         "overview": "Dreams.", "poster_path": "/p", "poster_url": None, "cast": ["A"]}


class FakeIG:
    def __init__(self, media=None):
        self.sent, self.media = [], media

    def send_text(self, to, text): self.sent.append(text)
    def send_image(self, to, url): self.sent.append("IMG")

    def download_media(self, url, max_bytes):
        if self.media is None:
            raise MediaUnavailable("x")
        return self.media


class FakeIdent:
    def identify(self, images, dialogue):
        return IdentificationResult("identified", 0.9, MOVIE)


def png():
    b = io.BytesIO(); Image.new("RGB", (40, 40), "blue").save(b, "PNG"); return b.getvalue()


def ev(mid, text=None, atts=None, sender="u1"):
    m = {"mid": mid}
    if text: m["text"] = text
    if atts: m["attachments"] = atts
    return {"sender": {"id": sender}, "message": m}


def count(app, sender="u1"):
    return usage_service.get_usage(usage_service.get_or_create_user(sender)).used


def test_greeting_gets_welcome_and_no_search(app):
    ig = FakeIG(); handle_messaging_event(ev("m1", "hi"), ig, FakeIdent)
    assert ig.sent == [messages.WELCOME] and count(app) == 0


def test_reel_link_asks_for_upload_without_counting(app):
    ig = FakeIG()
    handle_messaging_event(ev("m2", "https://www.instagram.com/reel/abc/"), ig, FakeIdent)
    assert ig.sent == [messages.REEL_INACCESSIBLE] and count(app) == 0


def test_shared_reel_attachment_and_video(app):
    ig = FakeIG()
    handle_messaging_event(ev("m3", atts=[{"type": "ig_reel", "payload": {"url": "https://x"}}]), ig, FakeIdent)
    handle_messaging_event(ev("m4", atts=[{"type": "video", "payload": {"url": "https://x"}}]), ig, FakeIdent)
    assert ig.sent == [messages.REEL_INACCESSIBLE, messages.VIDEO_PENDING] and count(app) == 0


def test_image_identified_counts_once_and_saves_history(app):
    ig = FakeIG(png())
    handle_messaging_event(ev("m5", atts=[{"type": "image", "payload": {"url": "https://a.fbcdn.net/i"}}]),
                           ig, FakeIdent)
    assert "Inception" in ig.sent[0] and count(app) == 1
    assert SearchHistory.query.count() == 1


def test_bad_image_not_counted(app):
    ig = FakeIG(b"junk")
    handle_messaging_event(ev("m6", atts=[{"type": "image", "payload": {"url": "https://a.fbcdn.net/i"}}]),
                           ig, FakeIdent)
    assert ig.sent == [messages.UNREADABLE] and count(app) == 0


def test_retry_with_same_mid_is_ignored(app):
    ig = FakeIG(png())
    e = ev("m7", atts=[{"type": "image", "payload": {"url": "https://a.fbcdn.net/i"}}])
    handle_messaging_event(e, ig, FakeIdent); handle_messaging_event(e, ig, FakeIdent)
    assert count(app) == 1 and len(ig.sent) == 1


def test_third_search_hits_limit(app):
    ig = FakeIG(png())
    for i in range(3):
        handle_messaging_event(ev(f"x{i}", atts=[{"type": "image", "payload": {"url": "https://a.fbcdn.net/i"}}]),
                               ig, FakeIdent)
    assert ig.sent[-1] == messages.LIMIT_REACHED and count(app) == 2


def test_echo_and_own_account_ignored(app):
    ig = FakeIG()
    e = ev("m8", "hello there my friend"); e["message"]["is_echo"] = True
    handle_messaging_event(e, ig, FakeIdent)
    handle_messaging_event(ev("m9", "hello there my friend", sender="999"), ig, FakeIdent)
    assert ig.sent == []


def test_media_host_allowlist():
    for bad in ["http://a.fbcdn.net/x", "https://evil.com/x", "https://169.254.169.254/x",
                "https://fbcdn.net.evil.com/x"]:
        try:
            InstagramService.download_media(bad, 100); assert False, bad
        except MediaUnavailable:
            pass


def test_webhook_verification(client):
    ok = client.get("/webhook/instagram?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=123")
    assert ok.status_code == 200 and ok.data == b"123"
    assert client.get("/webhook/instagram?hub.mode=subscribe&hub.verify_token=bad&hub.challenge=1").status_code == 403


def test_webhook_signature_required(client):
    body = json.dumps({"object": "instagram", "entry": []}).encode()
    assert client.post("/webhook/instagram", data=body).status_code == 403
    assert client.post("/webhook/instagram", data=body,
                       headers={"X-Hub-Signature-256": "sha256=deadbeef"}).status_code == 403
    sig = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
    assert client.post("/webhook/instagram", data=body,
                       headers={"X-Hub-Signature-256": sig}).status_code == 200
