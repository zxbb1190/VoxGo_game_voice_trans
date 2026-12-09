"""Stage a signed patch while VoxGo is running; installation belongs to the launcher."""
import base64
import json
from contextlib import contextmanager
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
from voxgo import network
import urllib.request

from voxgo.runtime.paths import packaged_root
from voxgo.update.checker import UpdateCheckResult
from voxgo.update.installer import download_package
from voxgo.update.patches import (
    APP, MAX_INDEX, METADATA, WORK, atomic_write, digest_bytes, encoded, identity, load_json,
    safe_path, verify_route,
)


def installed(root):
    path = safe_path(root, WORK + '/installed.json')
    return load_json(path) if path.exists() else {'revision': 0, 'files': load_json(root / METADATA)['files']}


def _patch_root():
    if getattr(sys, 'frozen', False):
        root = packaged_root()
        if Path(sys.executable).resolve() == root / APP:
            return root
    return None


def displayed_version(version):
    root = _patch_root()
    if root is not None:
        try:
            rev = int(os.environ.get('VOXGO_TRIAL_REVISION') or installed(root)['revision'])
            if rev and load_json(root / METADATA)['base'] == version:
                return f'{version} r{rev}'
        except (OSError, ValueError, KeyError):
            pass
    return version


@contextmanager
def file_lock(path, wait=False, existing=False):
    import msvcrt
    with path.open('rb' if existing else 'a+b') as handle:
        handle.seek(0)
        deadline = time.monotonic() + 150
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except PermissionError:
                if not wait or time.monotonic() >= deadline:
                    raise
                time.sleep(.1)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def acknowledge_startup():
    import re
    token = os.environ.pop('VOXGO_TRIAL_TOKEN', '')
    root = _patch_root()
    if re.fullmatch('[a-f0-9]{32}', token) and root is not None:
        atomic_write(safe_path(root, WORK + '/ready-' + token), b'ready')


def wait_for_commit():
    """Keep the overlay and wizard private until the launcher commits this trial."""
    from PyQt5.QtCore import QEventLoop, QTimer
    root = _patch_root()
    revision = int(os.environ['VOXGO_TRIAL_REVISION'])
    if root is None:
        raise RuntimeError('Missing update installation')
    loop = QEventLoop()
    timer = QTimer(loop)
    deadline = time.monotonic() + 95

    def check():
        if not (root / WORK / 'transaction').exists():
            loop.exit(0)
        elif time.monotonic() >= deadline:
            loop.exit(1)

    timer.timeout.connect(check)
    timer.start(50)
    # A live Qt event loop and a constructed overlay are required for health.
    QTimer.singleShot(0, acknowledge_startup)
    if loop.exec_() or installed(root)['revision'] != revision:
        raise RuntimeError('VoxGo update did not commit')


def fetch_index(base, edition, product_version=None):
    # Keep the original path exclusively for same-base r0 clients.
    folder = f'{base}/to-{product_version}' if product_version else base
    url = f'https://voxgo.cn/patches/{folder}/{edition}.json'
    try:
        with network.urlopen(url, timeout=8) as response:
            data = response.read(MAX_INDEX + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if len(data) > MAX_INDEX:
        raise ValueError('Patch index exceeds size limit')
    import json
    return json.loads(data)


def stage(root, index, download=download_package, cancelled=lambda: False, product_version=None):
    base = load_json(root / METADATA)
    current = installed(root)['revision']
    selected = verify_route(index, base, current)
    if not selected:
        return None
    target, route, _ = selected
    signed = json.loads(base64.b64decode(index['payload']))
    if signed.get('product_version') != product_version:
        raise ValueError('Signed patch targets another product version')
    tag = f'v{product_version}' if product_version else f"patch-v{base['base']}-r{target}"
    work = safe_path(root, WORK)
    work.mkdir(exist_ok=True)
    rejected = safe_path(work, 'rejected')
    if rejected.exists() and rejected.read_text('ascii') == str(target):
        return UpdateCheckResult('patch_repair')
    with file_lock(safe_path(work, 'download.lock')):
        pending = safe_path(work, 'pending')
        if pending.exists():
            return UpdateCheckResult('patch_ready')
        with tempfile.TemporaryDirectory(dir=work, prefix='download-') as temporary:
            candidate = Path(temporary) / 'pending'
            candidate.mkdir()
            url = ('https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/download/'
                   f"{tag}/{route['sha256']}.zip")
            class Cancellation:
                is_set = staticmethod(cancelled)
            archive = candidate / 'payload.zip'
            download(url, route['sha256'], archive, cancel=Cancellation(), max_bytes=route['size'])
            if archive.stat().st_size != route['size']:
                raise ValueError('Unexpected patch size')
            atomic_write(candidate / 'index.json', encoded(index))
            if cancelled():
                return None
            candidate.rename(pending)
    return UpdateCheckResult('patch_ready')


def check_patch(version, settings, cancelled, product_version=None):
    root = _patch_root()
    if root is None:
        return None
    base = load_json(root / METADATA)
    identity(version, base['edition'], 0)
    if settings.channel not in ('stable', 'beta'):
        return None
    if product_version:
        identity(product_version, base['edition'], 0)
        index = fetch_index(base['base'], base['edition'], product_version)
    elif base['base'] == version:
        index = fetch_index(version, base['edition'])
    else:
        return None
    if not index or cancelled():
        return None
    if product_version:
        state = installed(root)
        selected = verify_route(index, base, state['revision'])
        if not selected:
            return None
        signed = json.loads(base64.b64decode(index['payload']))
        if signed.get('product_version') != product_version:
            raise ValueError('Unexpected product version')
        if selected[1]['source_tree'] != digest_bytes(encoded(state['files'])):
            return None
    if not settings.enabled:
        if verify_route(index, base, installed(root)['revision']):
            return UpdateCheckResult('patch_available')
        return None
    return stage(root, index, cancelled=cancelled, product_version=product_version)

