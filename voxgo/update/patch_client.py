"""Stage a signed patch while VoxGo is running; installation belongs to the launcher."""
import base64
import json
from contextlib import contextmanager
import errno
import http.client
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from voxgo import network

from voxgo.runtime.paths import packaged_root
from voxgo.update.checker import UpdateCheckResult, UpdateInfo
from voxgo.update.installer import UpdateInstallError, UpdateStorageError, download_package
from voxgo.update.patch_sources import patch_urls
from voxgo.update.patches import (
    APP, MAX_INDEX, METADATA, WORK, atomic_write, digest_bytes, encoded, file_hash, identity, load_json,
    safe_path, verify_route,
)


def patch_enabled(root):
    for path in (root / 'user_settings.json', root / 'config.json', root / '_internal/config.json'):
        if path.is_file():
            try:
                settings = load_json(path).get('update', {})
                if 'enabled' in settings:
                    return settings['enabled'] is True
            except (OSError, ValueError, TypeError, AttributeError):
                return False
    return True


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


def pending_version(root):
    """Check the staged target before offering a restart or closing the running app."""
    pending = safe_path(root, WORK + '/pending')
    index = load_json(safe_path(pending, 'index.json'))
    base = load_json(root / METADATA)
    state = installed(root)
    selected = verify_route(index, base, state['revision'])
    if not selected or selected[1]['source_tree'] != digest_bytes(encoded(state['files'])):
        raise ValueError('Patch no longer matches this installation')
    target, route, _ = selected
    archive = safe_path(pending, 'payload.zip')
    if archive.stat().st_size != route['size'] or file_hash(archive) != route['sha256']:
        raise ValueError('Patch checksum mismatch')
    signed = json.loads(base64.b64decode(index['payload']))
    return signed.get('product_version') or f"{base['base']} r{target}"


def _download_patch(tag, route, archive, cancelled, download):
    from loguru import logger

    class Cancellation:
        is_set = staticmethod(cancelled)

    digest, size = route['sha256'], route['size']
    urls = patch_urls(tag, digest)
    for url in urls:
        if cancelled():
            return False
        try:
            options = dict(cancel=Cancellation(), max_bytes=size)
            if download is None:
                download_package(url, digest, archive, patch=True, **options)
            else:
                download(url, digest, archive, **options)
                if file_hash(archive) != digest:
                    raise UpdateInstallError('Patch checksum mismatch')
            if archive.stat().st_size != size:
                raise UpdateInstallError('Unexpected patch size')
            logger.info('Patch verified from {}', urlparse(url).hostname if download is None else 'local copy')
            return True
        except (OSError, http.client.HTTPException, UpdateInstallError, ValueError) as exc:
            archive.unlink(missing_ok=True)
            if cancelled():
                return False
            if (url == urls[-1] or isinstance(exc, (PermissionError, UpdateStorageError))
                    or getattr(exc, 'errno', None) in (errno.ENOSPC, errno.EROFS)):
                raise
            logger.warning('Patch source {} failed ({}), retrying via {}',
                           urlparse(url).hostname, type(exc).__name__, urlparse(urls[-1]).hostname)
    return False


def stage(root, index, download=None, cancelled=lambda: False, product_version=None):
    base = load_json(root / METADATA)
    current = installed(root)['revision']
    selected = verify_route(index, base, current)
    if not selected:
        return None
    target, route, _ = selected
    signed = json.loads(base64.b64decode(index['payload']))
    if signed.get('product_version') != product_version:
        raise ValueError('Signed patch targets another product version')
    version = product_version or f"{base['base']} r{target}"
    ready = UpdateCheckResult('patch_ready', update=UpdateInfo(latest=version))
    tag = f'v{product_version}' if product_version else f"patch-v{base['base']}-r{target}"
    work = safe_path(root, WORK)
    work.mkdir(exist_ok=True)
    rejected = safe_path(work, 'rejected')
    if rejected.exists() and rejected.read_text('ascii') == str(target):
        return UpdateCheckResult('patch_repair')
    with file_lock(safe_path(work, 'download.lock')):
        pending = safe_path(work, 'pending')
        if pending.exists():
            if pending_version(root) != version:
                raise ValueError('Another patch is already staged')
            return ready
        with tempfile.TemporaryDirectory(dir=work, prefix='download-') as temporary:
            candidate = Path(temporary) / 'pending'
            candidate.mkdir()
            archive = candidate / 'payload.zip'
            if not _download_patch(tag, route, archive, cancelled, download):
                return None
            atomic_write(candidate / 'index.json', encoded(index))
            if cancelled():
                return None
            candidate.rename(pending)
    return ready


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

