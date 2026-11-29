"""Instagram Messaging API client (official Meta Graph API only)."""
import logging
from urllib.parse import urlparse

import requests
from flask import current_app

log = logging.getLogger(__name__)

# Only fetch media from Meta's own CDNs (prevents SSRF via crafted attachment URLs).
ALLOWED_HOST_SUFFIXES = (".fbcdn.net", ".cdninstagram.com", ".fbsbx.com")


class InstagramError(RuntimeError):
    pass


class MediaUnavailable(InstagramError):
    pass


class InstagramService:
    def __init__(self, token: str, version: str = "v23.0", base: str = ""):
        if not token:
            raise InstagramError("META_ACCESS_TOKEN is not configured.")
        self.token = token
        self.version = version
        # Instagram-Login tokens start with "IG"; Facebook-style tokens start with "EAA".
        self.base = base or ("https://graph.instagram.com" if token.startswith("IG")
                             else "https://graph.facebook.com")

    def _send(self, recipient_id: str, message: dict) -> None:
        try:
            r = requests.post(
                f"{self.base}/{self.version}/me/messages",
                headers={"Authorization": f"Bearer {self.token}"},
                json={"recipient": {"id": recipient_id}, "message": message}, timeout=15)
        except requests.RequestException as exc:
            log.error("Instagram send failed: %s", type(exc).__name__)
            raise InstagramError("Could not reach Instagram.") from exc
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                log.error("Instagram send HTTP %s code=%s sub=%s msg=%s", r.status_code,
                          err.get("code"), err.get("error_subcode"), str(err.get("message"))[:150])
            except ValueError:
                log.error("Instagram send HTTP %s", r.status_code)
            raise InstagramError(f"Instagram returned HTTP {r.status_code}.")

    def send_text(self, recipient_id: str, text: str) -> None:
        self._send(recipient_id, {"text": text[:1000]})

    def send_image(self, recipient_id: str, url: str) -> None:
        self._send(recipient_id, {"attachment": {"type": "image", "payload": {"url": url}}})

    @staticmethod
    def download_media(url: str, max_bytes: int) -> bytes:
        p = urlparse(url or "")
        host = (p.hostname or "").lower()
        if p.scheme != "https" or not host.endswith(ALLOWED_HOST_SUFFIXES):
            raise MediaUnavailable("Media host not allowed.")
        try:
            r = requests.get(url, stream=True, timeout=20, allow_redirects=False)
            if r.status_code != 200:
                raise MediaUnavailable(f"Media HTTP {r.status_code}.")
            data = b""
            for chunk in r.iter_content(65536):
                data += chunk
                if len(data) > max_bytes:
                    raise MediaUnavailable("Media too large.")
            return data
        except requests.RequestException as exc:
            raise MediaUnavailable("Media download failed.") from exc


def from_config() -> InstagramService:
    c = current_app.config
    return InstagramService(c["META_ACCESS_TOKEN"], c["META_GRAPH_VERSION"], c["META_GRAPH_BASE"])
