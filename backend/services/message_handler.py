"""Turns one Instagram messaging event into a CineReel reply.

Rules: invalid/empty/unsupported input never consumes a search; webhook retries
are deduplicated by message ID; the daily limit is enforced server-side.
"""
import hashlib
import logging
import re

from flask import current_app

from services import messages, usage_service
from services.ai_provider import AIProviderError
from services.history_service import save_search
from services.image_utils import InvalidInputError, prepare_image
from services.instagram_service import InstagramError, MediaUnavailable
from services.tmdb_service import TMDBError

log = logging.getLogger(__name__)
INSTAGRAM_URL = re.compile(r"https?://(?:www\.)?instagram\.com/\S+", re.I)
LINK_TYPES = {"share", "ig_reel", "reel", "ig_post", "story_mention"}
MIN_DIALOGUE_WORDS = 4  # shorter text (e.g. "hi") gets the welcome message


def handle_messaging_event(ev: dict, ig, identifier_factory) -> None:
    msg = ev.get("message")
    if not isinstance(msg, dict) or msg.get("is_echo"):
        return
    sender = str((ev.get("sender") or {}).get("id") or "")
    if not sender or sender == str(current_app.config.get("INSTAGRAM_ACCOUNT_ID") or ""):
        return
    mid = msg.get("mid")
    if mid and not usage_service.claim_event(str(mid), "message"):
        return  # retry/replay

    user = usage_service.get_or_create_user(sender)
    text = (msg.get("text") or "").strip()
    image_urls, link, video, other = [], False, False, False
    for a in msg.get("attachments") or []:
        if not isinstance(a, dict):
            continue
        t, url = a.get("type"), (a.get("payload") or {}).get("url")
        if t == "image" and url:
            image_urls.append(url)
        elif t == "video":
            video = True
        elif t in LINK_TYPES:
            link = True
        else:
            other = True
    dialogue = None
    if INSTAGRAM_URL.search(text):
        link = True
    elif len(text.split()) >= MIN_DIALOGUE_WORDS:
        dialogue = text

    if not image_urls and not dialogue:
        ig.send_text(sender, messages.REEL_INACCESSIBLE if link else
                     messages.VIDEO_PENDING if video else
                     messages.UNSUPPORTED if other else messages.WELCOME)
        return

    cfg = current_app.config
    try:
        images = [prepare_image(ig.download_media(u, cfg["MAX_IMAGE_BYTES"]), cfg["MAX_IMAGE_BYTES"])
                  for u in image_urls[: cfg["MAX_IMAGES_PER_REQUEST"]]]
    except (MediaUnavailable, InvalidInputError):
        ig.send_text(sender, messages.UNREADABLE)
        return

    result = usage_service.consume_search(user)
    if not result.allowed:
        ig.send_text(sender, messages.LIMIT_REACHED)
        return

    ref = "dm:" + hashlib.sha256(b"".join(images) or (dialogue or "").encode()).hexdigest()[:16]
    kind = "image" if images else "text"
    try:
        res = identifier_factory().identify(images, dialogue)
    except (AIProviderError, TMDBError) as exc:
        log.error("Identification failed: %s", exc)
        save_search(user.id, kind, ref, None, "error")
        ig.send_text(sender, messages.ERROR)
        return

    save_search(user.id, kind, ref, res, res.status)
    if res.status == "identified":
        ig.send_text(sender, messages.identified(res.movie, res.confidence))
        if res.movie.get("poster_url"):
            try:
                ig.send_image(sender, res.movie["poster_url"])
            except InstagramError:
                pass  # poster is a bonus; the text reply already went out
    else:
        ig.send_text(sender, messages.FAILED)
