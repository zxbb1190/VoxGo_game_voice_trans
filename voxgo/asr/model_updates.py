"""Optional CPU Base downloads. The ASR worker alone may load/unload a model."""
from dataclasses import dataclass
from pathlib import Path
import re
import secrets
import shutil
import threading
import time

from loguru import logger

from voxgo.asr import model_catalog as catalog
from voxgo.update.patches import atomic_write, encoded, load_json, safe_path


@dataclass(frozen=True)
class Candidate:
    role: str
    path: Path
    version: str
    identity: str


class BaseUpdates:
    def __init__(self, root, wake, key=catalog.PUBLIC_KEY):
        self.root = Path(root)
        self.key = key
        self.wake = wake
        self.lock = threading.RLock()
        self.stopped = threading.Event()
        self.reload = threading.Event()
        self.active = {}
        self.status = {}
        self.jobs = {}
        self.checked = {}
        self.online = set()
        self.last_speech = 0.0
        self.automatic = self.background = True
        self.source, self.endpoint = "modelscope", ""
        self.rejected = set()
        self.legacy = False
        self.inventory_known = False

    def configure(self, config, cpu_base):
        with self.lock:
            self.source = config.model_download_source
            self.endpoint = config.model_download_endpoint
            self.automatic = config.check_asr_updates is True
            self.background = config.download_asr_updates is True
            eligible = cpu_base and not config.local_files_only and self.inventory_known and not self.legacy
            self.online = {"general"} if eligible else set()

    def activated(self, candidate):
        with self.lock:
            self.active[candidate.role] = candidate
            if self.status.get(candidate.role) == ("ready", candidate.version):
                self.status[candidate.role] = ("current", candidate.version)

    def in_fallback(self, role):
        return self.status.get(role, (None,))[0] == "fallback"

    def check_due(self):
        """Called by the app timer. No file or network I/O on the Qt thread."""
        if not self.automatic or self.stopped.is_set():
            return
        for role in self.online:
            if role in self.active:
                self.request(role)

    def _discard(self, role, item):
        # Only remove our own redundant, independently verified copies. Never
        # recurse through a user cache, an unrecognized file or a link.
        try:
            release, path = self._entry(role, item)
            catalog.validate(path, release)
            for name in release.files:
                safe_path(path, name).unlink()
            path.rmdir()
        except Exception as exc:
            logger.debug("ASR retained old copy ({})", type(exc).__name__)

    def _path(self, role, name):
        if role not in catalog.FILES:
            raise ValueError("Unknown ASR role")
        return safe_path(self.root, f"voxgo-asr/{role}/{name}")

    def _state(self, role):
        path = self._path(role, "state.json")
        if path.is_file():
            try:
                data = load_json(path)
                if isinstance(data, dict) and isinstance(data.get("copies"), list):
                    return data
            except (OSError, ValueError):
                logger.warning("Unreadable ASR cache metadata for {}", role)
        return {"copies": []}

    def _save(self, role, state):
        path = self._path(role, "state.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, encoded(state))

    def _entry(self, role, item):
        pinned = catalog.pinned_general()
        release = (pinned if role == pinned.role and item["release"] == pinned.envelope
                   else catalog.verify(item["release"], role, self.key))
        if not re.fullmatch(r"files-[a-z0-9_]{8,32}", item["dir"]):
            raise ValueError("Bad ASR cache path")
        return release, self._path(role, item["dir"])

    def candidates(self, role):
        """Verify stored bytes against the pinned release or a signed catalog."""
        try:
            with self.lock:
                copies = self._state(role)["copies"][:2]
            for item in copies:
                try:
                    release, path = self._entry(role, item)
                    if (role, release.identity) in self.rejected:
                        continue
                    catalog.validate(path, release)
                except Exception as exc:
                    logger.warning("Ignoring invalid cached {} model ({})", role, type(exc).__name__)
                    continue
                yield Candidate(role, path, release.version, release.identity)
        except Exception as exc:
            logger.warning("ASR cache unavailable ({})", type(exc).__name__)
        if role == "general":
            # Fresh Full installs carry the same pinned files as Lite. Never modify
            # the bundled copy when rejecting a revision or rotating the cache.
            release = catalog.pinned_general()
            if (role, release.identity) in self.rejected:
                return
            try:
                folder = self._path(role, "bundled")
                if folder.is_dir():
                    catalog.validate(folder, release)
                    yield Candidate(role, folder, release.version, release.identity)
            except (OSError, ValueError) as exc:
                logger.warning("Bundled Base unavailable ({})", type(exc).__name__)

    def reject(self, candidate):
        """Quarantine a native load/decode failure, retain the previous valid release."""
        role = candidate.role
        with self.lock:
            self.rejected.add((role, candidate.identity))
            self.active.pop(role, None)
            self.status[role] = ("fallback", candidate.version)
            if candidate.path.name == "bundled":
                return
            try:
                state = self._state(role)
                # Keep the rejected revision on disk until the next successful
                # update. Do not touch it during native inference or Qt actions.
                rows = state["copies"]
                state["copies"] = [row for row in rows if row["dir"] != candidate.path.name]
                state["retired"] = state.get("retired", []) + [row for row in rows if row["dir"] == candidate.path.name]
                state["blocked"] = candidate.identity
                self._save(role, state)
            except Exception as exc:
                logger.warning("Could not persist ASR rollback ({})", type(exc).__name__)

    def _cohort(self, role):
        path = self._path(role, "cohort")
        if path.exists():
            n = int(path.read_text(encoding="ascii"))
            if 0 <= n < 100:
                return n
        n = secrets.randbelow(100)
        atomic_write(path, str(n).encode("ascii"))
        return n

    def _sync(self, role, initial, manual):
        def cancelled():
            return (self.stopped.is_set() or role not in self.online
                    or (not initial and not manual and not (self.automatic and self.background)))

        if self.stopped.is_set() or role not in self.online:
            return
        self.status[role] = ("checking", "")
        # New installs need no live update feed. Never reset an existing
        # signed version floor to the pinned bootstrap revision.
        pinned = catalog.pinned_general()
        saved = self._state(role)
        if initial and (not saved.get("highest") or
                        (saved["highest"] == pinned.version and saved.get("identity") == pinned.identity
                         and saved.get("blocked") != pinned.identity)):
            release = pinned
        else:
            release = catalog.latest(role, self.key)
        parent = self._path(role, "state.json").parent
        parent.mkdir(parents=True, exist_ok=True)
        if release.rollout < 100 and self._cohort(role) >= release.rollout:
            self.status[role] = ("deferred", "")
            return
        with self.lock:
            state = self._state(role)
            if state.get("blocked") == release.identity and not manual:
                self.status[role] = ("fallback", release.version)
                return
            floor = state.get("highest", "0.0.0")
            if catalog.version(release.version) < catalog.version(floor):
                raise ValueError("Stale model release")
            if release.version == floor and release.identity != state.get("identity"):
                raise ValueError("Model version reused")
        current = next(self.candidates(role), None)
        if current and (catalog.version(current.version) > catalog.version(release.version)
                        or current.identity == release.identity):
            self.status[role] = ("current", current.version)
            return
        if not initial and not manual and not self.background:
            self.status[role] = ("available", release.version)
            return
        if not initial and not manual:
            self.status[role] = ("waiting", release.version)
            while time.monotonic() - self.last_speech < 5:
                if cancelled() or self.stopped.wait(.5):
                    raise InterruptedError()

        def progress(mirror, done, total):
            self.status[role] = ("downloading", f"{mirror}  {int(done * 100 / total)}%")
            if initial and self.progress:
                self.progress(mirror, done, total)

        target = catalog.download(parent, release, self.source, self.endpoint, progress, cancelled)
        try:
            with self.lock:
                if cancelled():
                    raise InterruptedError()
                state = self._state(role)
                copies = [{"release": release.envelope, "dir": target.name}]
                if current and current.path.name != "bundled":
                    copies.extend(row for row in state["copies"] if row.get("dir") == current.path.name)
                retired = state.get("retired", []) + state["copies"]
                self._save(role, dict(copies=copies[:2], highest=release.version, identity=release.identity))
                self.rejected.discard((role, release.identity))
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise
        self.status[role] = ("ready", release.version)
        if not initial:
            self.reload.set()
            self.wake()
        kept = {row["dir"] for row in copies[:2]}
        for item in retired:
            if isinstance(item, dict) and item.get("dir") not in kept:
                self._discard(role, item)

    def _run(self, role, initial, manual):
        try:
            self._sync(role, initial, manual)
        except InterruptedError:
            self.status[role] = ("paused", "")
            with self.lock:
                self.checked = {k: v for k, v in self.checked.items() if k[0] != role}
        except Exception as exc:
            logger.warning("ASR {} update unavailable ({})", role, type(exc).__name__)
            self.status[role] = ("error", "")
        finally:
            with self.lock:
                self.jobs.pop(role, None)

    def request(self, role, *, initial=False, manual=False, progress=None):
        # First-time general setup runs on the startup worker like the old Lite
        # downloader. Subsequent updates run off the ASR worker.
        with self.lock:
            if self.stopped.is_set() or role not in self.online or role in self.jobs:
                return False
            signature = role, self.source, self.endpoint
            if not manual:
                if not initial and not self.automatic:
                    return False
                if time.monotonic() - self.checked.get(signature, float("-inf")) < (60 if initial else 21600):
                    return False
            self.checked[signature] = time.monotonic()
            if initial:
                self.jobs[role] = threading.current_thread()
                self.progress = progress
            else:
                t = threading.Thread(target=self._run, args=(role, initial, manual),
                                     name=f"asr-{role}-download", daemon=True)
                self.jobs[role] = t
                t.start()
                return True
        self._run(role, initial, manual)
        return True

    def snapshot(self, role):
        with self.lock:
            return (self.active.get(role), self.status.get(role, ("", "")),
                    role in self.online and role not in self.jobs)

    def close(self):
        self.stopped.set()
