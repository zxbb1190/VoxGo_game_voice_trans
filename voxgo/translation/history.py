"""In-memory, session-scoped history for explicitly enabled subtitle context."""
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Turn:
    generation: int
    direction: tuple
    order: int
    depth: int


class SubtitleHistory:
    """Reads see only completed pairs. A clear invalidates outstanding writers."""

    def __init__(self):
        self._lock = threading.Lock()
        self._generation = 0
        self._route = None
        self._turns = {}
        self._order = 0

    def clear(self):
        with self._lock:
            self._reset(None)

    def _reset(self, route):
        self._route = route
        self._generation += 1
        self._turns.clear()
        self._order = 0

    def begin(self, config, direction):
        route = None
        depth = config.context_messages
        if depth > 0:
            from voxgo.config.manager import translation_route
            route = translation_route(config)
        with self._lock:
            if self._route != route:
                self._reset(route)
            if not route:
                return None, []
            self._order += 1
            turn = Turn(self._generation, direction, self._order, depth)
            return turn, self._messages(direction)

    def _messages(self, direction):
        return [dict(message) for _, user, answer in self._turns.get(direction, ())
                for message in (user, answer)]

    def messages(self, direction):
        with self._lock:
            return self._messages(direction)

    def complete(self, turn, user, translated):
        with self._lock:
            if turn.generation != self._generation:
                return
            turns = self._turns.setdefault(turn.direction, [])
            turns.append((turn.order, dict(user), {"role": "assistant", "content": translated}))
            turns.sort(key=lambda row: row[0])
            del turns[:-turn.depth]
