"""Bounded admission and expiry for real-time work. No model or UI dependencies."""
import asyncio
import queue
import sys
import time
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Callable

if sys.version_info >= (3, 11):
    from asyncio import timeout
else:
    from async_timeout import timeout  # Provided by aiohttp on Python 3.10.


# Task-local so existing translator adapters retain their public call signature.
_current_ticket = ContextVar("translation_ticket", default=None)


def begin_translation_request():
    ticket = _current_ticket.get()
    if ticket is not None:
        ticket.remaining()
        ticket.started = True
        ticket.progress_at = time.monotonic()
        if ticket.trace is not None:
            ticket.trace.request_started_monotonic = ticket.progress_at


def mark_translation_content(now=None):
    """Only nonblank translation text counts as progress, never SSE keepalives."""
    ticket = _current_ticket.get()
    if ticket is None:
        return
    ticket.progress_at = time.monotonic() if now is None else now
    if ticket.trace is not None and not ticket.trace.first_content_monotonic:
        ticket.trace.first_content_monotonic = ticket.progress_at


def translation_preview_callback():
    ticket = _current_ticket.get()
    if ticket is None or ticket.preview is None:
        return None

    def publish(text):
        if _current_ticket.get() is ticket and translation_can_commit():
            ticket.preview(text)

    return publish


def translation_can_commit():
    """Provider completion can race a pause or an expired subtitle deadline."""
    ticket = _current_ticket.get()
    return ticket is None or (not ticket.superseded and ticket.current() and time.monotonic() < ticket.deadline)


def weak_expired(trace, max_age, now=None):
    if max_age <= 0:
        return False
    if trace.detected_monotonic:
        return time.monotonic() - trace.detected_monotonic >= max_age
    # Imported traces can predate monotonic timestamps.
    return now is not None and trace.speech_detected_at > 0 and now - trace.speech_detected_at >= max_age


class SpeechQueue(queue.Queue):
    """One stable queue. Resizing and priority decisions are atomic with get()."""

    def __init__(self, capacity, is_weak, merge):
        super().__init__(capacity)
        self._weak = is_weak
        self._merge = merge
        self._closed = False

    def _oldest_weak(self):
        return next((i for i, item in enumerate(self.queue) if self._weak(item)), None)

    def _discard(self, index):
        item = self.queue[index]
        del self.queue[index]
        self.unfinished_tasks -= 1
        if not self.unfinished_tasks:
            self.all_tasks_done.notify_all()
        self.not_full.notify()
        return item

    def resize(self, capacity):
        dropped = []
        with self.mutex:
            self.maxsize = max(1, capacity)
            while self._qsize() > self.maxsize:
                dropped.append(self._discard(self._oldest_weak() or 0))
            self.not_full.notify_all()
        return dropped

    def offer(self, item):
        """Return the discarded item, or None if accepted or merged."""
        with self.mutex:
            if self._closed:
                return item
            dropped = None
            weak = self._weak(item)
            if self._qsize() >= self.maxsize:
                if weak:
                    for i, other in enumerate(self.queue):
                        merged = self._merge(other, item)
                        if merged is not None:
                            self.queue[i] = merged
                            return None
                index = self._oldest_weak()
                if index is None and weak:
                    return item
                dropped = self._discard(index or 0)
            before = None if weak else self._oldest_weak()
            self._put(item)
            if before is not None:
                self.queue.insert(before, self.queue.pop())
            self.unfinished_tasks += 1
            self.not_empty.notify()
            return dropped

    def clear(self):
        with self.mutex:
            return [self._discard(0) for _ in range(self._qsize())]

    def close(self):
        with self.mutex:
            self._closed = True

    def reopen(self):
        with self.mutex:
            self._closed = False


def translation_concurrency(config):
    try:
        value = int(getattr(config, "max_concurrent_requests", 2) or 2)
    except (ValueError, TypeError, OverflowError):
        value = 2
    return max(1, min(4, value))


class SkipTranslation(Exception):
    """An admission or deadline decision, never a provider failure."""


@dataclass(eq=False)
class TranslationTicket:
    deadline: float
    current: Callable[[], bool]
    started: bool = False
    superseded: bool = False
    preview: Callable[[str], None] | None = field(default=None, repr=False)
    trace: object = field(default=None, repr=False)
    progress_at: float = 0.0
    stalled: bool = False

    @asynccontextmanager
    async def run(self):
        async with timeout(self.remaining()):
            token = _current_ticket.set(self)
            try:
                yield
            finally:
                _current_ticket.reset(token)

    def remaining(self):
        if self.superseded:
            raise SkipTranslation("stalled" if self.stalled else "overload")
        if not self.current():
            raise SkipTranslation("cancelled")
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise SkipTranslation("expired")
        return remaining


@dataclass(frozen=True, eq=False)
class TranslationJob:
    item_id: str
    text: str = field(repr=False)
    detected_language: str
    trace: object
    probability: float
    revision: int
    config: object = field(repr=False)
    ticket: TranslationTicket
    cached: bool
    speech_time: float
    queued_at: float = field(default_factory=time.monotonic)

    @property
    def live_serial(self):
        return (not self.cached and getattr(self.trace, "latency_mode", "") == "fast"
                and self.config.provider in ("openai_compatible", "google")
                and not self.config.context_messages and translation_concurrency(self.config) == 1)


class TranslationScheduler:
    """Admission and dispatch run under the runtime lock. No I/O or awaits here."""

    WAITING = 3
    # Seconds. The configured deadline always wins, even during a stall.
    STALE_SPEECH = 10.0
    NO_PROGRESS = 4.0
    WAIT_GRACE = 1.5

    def __init__(self):
        self.waiting = []
        self._running = {}
        self._workers = {False: 0, True: 0}
        self._wake_on_pressure = None

    def _replacement(self, job, eligible):
        job.ticket.remaining()
        limit = 1 if job.cached else translation_concurrency(job.config) + self.WAITING
        used = sum(other.cached == job.cached for other in (*self._running, *self.waiting))
        if used < limit:
            return None
        oldest = min((other for other in eligible if other.cached == job.cached),
                     key=lambda other: other.speech_time, default=None)
        if oldest is None or oldest.speech_time > job.speech_time:
            raise SkipTranslation("overload")
        return oldest

    def offer(self, job):
        """Replace only unsent work here. The owner loop handles stalled requests."""
        dropped = self._replacement(job, self.waiting)
        if dropped is not None:
            self.waiting.remove(dropped)
        self.waiting.append(job)
        if job.live_serial and self._wake_on_pressure is not None:
            wake, self._wake_on_pressure = self._wake_on_pressure, None
            wake()
        return dropped

    def _fresh_waiters(self, job, now):
        return (w for w in self.waiting if w.live_serial and w.speech_time > job.speech_time
                and w.ticket.deadline > now and w.ticket.current())

    def stale_waiter(self, job):
        """Skip an obsolete unsent line only when a fresher one can run instead."""
        now = time.monotonic()
        return (job.live_serial and now - job.speech_time >= self.STALE_SPEECH
                and any(self._fresh_waiters(job, now)))

    @contextmanager
    def watch_stall(self, job, lock):
        """One alarm for the serial worker, armed only when a newer line waits."""
        if not job.live_serial:
            yield
            return
        loop = asyncio.get_running_loop()
        owner = asyncio.current_task()
        ticket = job.ticket
        alarm = None
        active = True

        def wake():
            loop.call_soon_threadsafe(check)

        def check():
            nonlocal alarm
            with lock:
                now = time.monotonic()
                if not active or job not in self._running or not ticket.current() or now >= ticket.deadline:
                    return
                first = min((w.queued_at for w in self._fresh_waiters(job, now)), default=None)
                if first is None:
                    self._wake_on_pressure = wake
                    return
                due = max(job.speech_time + self.STALE_SPEECH, first + self.WAIT_GRACE,
                          (ticket.progress_at or now) + self.NO_PROGRESS)
                if due >= ticket.deadline:
                    return
                if due > now:
                    alarm = loop.call_later(due - now, check)
                else:
                    ticket.stalled = ticket.superseded = True
                    owner.cancel()

        check()
        try:
            yield
        finally:
            with lock:
                active = False
                if self._wake_on_pressure is wake:
                    self._wake_on_pressure = None
                if alarm is not None:
                    alarm.cancel()
            # The worker serves subsequent jobs. Consume only this guard's
            # cancellation, leaving any concurrent shutdown cancellation intact.
            if ticket.stalled and hasattr(owner, "uncancel"):
                owner.uncancel()

    def claim_direct(self, job, task):
        """Direct awaiters own their tasks. Only replace unsent work on this loop."""
        eligible = (other for other, owner in self._running.items() if owner is not None
                    and owner.get_loop() is task.get_loop() and not other.ticket.started)
        dropped = self._replacement(job, eligible)
        previous = None
        if dropped is not None:
            dropped.ticket.superseded = True
            previous = self._running.pop(dropped)
        self._running[job] = task
        return previous

    def needs_worker(self, job):
        limit = 1 if job.cached else translation_concurrency(job.config)
        if self._workers[job.cached] >= limit:
            return False
        self._workers[job.cached] += 1
        return True

    def take(self, cached):
        candidates = (item for item in self.waiting if item.cached == cached)
        job = min(candidates, key=lambda item: item.speech_time, default=None)
        if job is not None:
            self.waiting.remove(job)
            self._running[job] = None
        return job

    def finish_worker(self, cached):
        self._workers[cached] -= 1

    def release(self, job):
        self._running.pop(job, None)

    def reset(self):
        self._wake_on_pressure = None
        waiting, self.waiting = self.waiting, []
        self._running.clear()
        self._workers = {False: 0, True: 0}
        return waiting
