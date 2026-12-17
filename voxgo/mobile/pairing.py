"""Ephemeral, single-use invitations. Only the desktop can issue one."""
import secrets
import threading
import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class MobileStatus:
    enabled: bool = False
    busy: bool = False
    authorized: int = 0
    pairing_url: str = field(default="", repr=False)


class MobilePairing:
    TTL = 120

    def __init__(self):
        self._lock = threading.Lock()
        self._invite = ""
        self._expires = 0
        self._sessions = set()
        self.revoked = threading.Event()

    def invite(self):
        with self._lock:
            if self.revoked.is_set():
                return ""
            self._invite = secrets.token_urlsafe(32)
            self._expires = time.monotonic() + self.TTL
            return self._invite

    def _valid_invite(self):
        if time.monotonic() >= self._expires:
            self._invite = ""
        return self._invite

    def status(self, base_url):
        with self._lock:
            code = self._valid_invite()
            return MobileStatus(enabled=not self.revoked.is_set(), authorized=len(self._sessions),
                                pairing_url=f"{base_url}#{code}" if code else "")

    def authorize(self, request):
        if not isinstance(request, dict):
            return None
        token = request.get("token")
        if not isinstance(token, str) or not token or not token.isascii() or len(token) > 64:
            return None
        with self._lock:
            if self.revoked.is_set():
                return None
            if request.get("type") == "resume" and token in self._sessions:
                return token
            if request.get("type") == "pair" and secrets.compare_digest(token, self._valid_invite()):
                self._invite = ""
                session = secrets.token_urlsafe(32)
                self._sessions.add(session)
                return session
            return None

    def revoke(self):
        with self._lock:
            self.revoked.set()
            self._sessions.clear()
            self._invite = ""
