"""Session identity shared by capture, recognition, translation and delivery."""
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable


@dataclass
class SessionManager:
    """Qt owns transitions. Workers read the revision and gate, never hold an I/O lock."""

    invalidate: Callable[[str], None]
    revision: int = 1
    paused: bool = False
    stopping: bool = False
    _changing: int = 0

    @property
    def blocked(self):
        return self.stopping or self.paused or bool(self._changing)

    def accepts(self, revision):
        # Revision zero is reserved for unversioned external integrations.
        return not self.blocked and (not revision or revision == self.revision)

    @contextmanager
    def change(self, reason, *, paused=None):
        """Close admission before invalidating work and installing new settings."""
        self._changing += 1
        self.revision += 1
        try:
            if paused is not None and not self.stopping:
                self.paused = paused
            self.invalidate(reason)
            yield self.revision
        finally:
            self._changing -= 1

    def reset(self, reason, *, paused=None):
        with self.change(reason, paused=paused):
            return self.revision

    def toggle_pause(self):
        if not self.stopping:
            reason = "translation_resumed" if self.paused else "translation_paused"
            self.reset(reason, paused=not self.paused)

    def stop(self):
        if not self.stopping:
            self.stopping = True
            self.paused = True
            self.revision += 1
