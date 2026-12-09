"""Install a signed patch before the app starts. A durable journal precedes all mutations."""
import errno
import os
from pathlib import Path
import shutil
import tempfile
import uuid
import zipfile

from voxgo.package_info import read_package_type
from voxgo.update.patch_client import installed
from voxgo.update.patches import (
    MAX_PAYLOAD, METADATA, WORK, atomic_write, digest_bytes, encoded, file_hash,
    load_json, next_inventory, safe_path, verify_route,
)


def copy_atomic(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        with source.open('rb') as src, tmp.open('wb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def restore(root, txn, changes):
    for name, before, after in reversed(changes):
        path = safe_path(root, name)
        if before is None:
            path.unlink(missing_ok=True)
        else:
            backup = safe_path(txn / 'old', name)
            if backup.exists():
                if file_hash(backup) != before:
                    raise ValueError('Damaged rollback backup')
                os.replace(backup, path)
            elif not path.is_file() or file_hash(path) != before:
                raise ValueError('Missing rollback backup')


def discard(directory):
    # First make this directory invisible to recovery. Cleanup can be interrupted.
    if directory.exists():
        garbage = directory.with_name('discard-' + uuid.uuid4().hex)
        directory.rename(garbage)
        shutil.rmtree(garbage, ignore_errors=True)


def prepare(root, txn, route, files, progress):
    archive = safe_path(txn, 'payload.zip')
    if archive.stat().st_size != route['size'] or file_hash(archive) != route['sha256']:
        raise ValueError('Patch download no longer matches the signed index')
    # Check every publisher-owned file, without traversing model or user folders.
    for index, (name, expected) in enumerate(files.items(), 1):
        if file_hash(safe_path(root, name)) != expected:
            raise ValueError('Installed files differ from this build')
        progress('verify', 5 + 65 * index // len(files))
    progress('prepare', 72)
    replacements = {n: after for n, _, after in route['changes'] if after is not None}
    with zipfile.ZipFile(archive) as patch:
        members = patch.infolist()
        if (len(members) != len(replacements) or {i.filename for i in members} != replacements.keys()
                or sum(i.file_size for i in members) > MAX_PAYLOAD):
            raise ValueError('Patch entries differ from the signed plan')
        backup_bytes = sum(safe_path(root, name).stat().st_size for name, before, _ in route['changes'] if before)
        needed = sum(i.file_size for i in members) + backup_bytes + 16 * 1024**2
        if shutil.disk_usage(root).free < needed:
            raise OSError(errno.ENOSPC, 'Insufficient space to prepare the patch and rollback files')
        for member in members:
            target = safe_path(txn / 'new', member.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            with patch.open(member) as src, target.open('xb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            if file_hash(target) != replacements[member.filename]:
                raise ValueError('Patch file checksum mismatch')
    for name, before, _ in route['changes']:
        path = safe_path(root, name)
        if before is None:
            if path.exists():
                raise ValueError('A new file would overwrite a local file')
        else:
            copy_atomic(path, safe_path(txn / 'old', name))


def launch_updated(root, start_trial, progress=lambda stage, percent: None):
    """Return a healthy child, or None to start the previous version normally."""
    work = safe_path(root, WORK)
    pending, txn = safe_path(work, 'pending'), safe_path(work, 'transaction')
    if not txn.exists() and not pending.exists():
        return None
    recovering = txn.exists()
    progress('restore' if recovering else 'verify', 3)
    if not recovering:
        try:
            pending.rename(txn)
        except PermissionError:
            return None  # A read-only installation can still run its current version.
    dirty = safe_path(txn, 'applying')
    selected = None
    try:
        base = load_json(root / METADATA)
        if base['edition'] != read_package_type(root / '_internal/package-info.json'):
            raise ValueError('Package marker differs from the transition base')
        state = installed(root)
        selected = verify_route(load_json(safe_path(txn, 'index.json')), base, state['revision'])
        # installed.json was committed immediately after the health handshake.
        if not selected:
            discard(txn)
            return None
        target, route, target_tree = selected
        files = state['files']
        if digest_bytes(encoded(files)) != route['source_tree']:
            raise ValueError('Unexpected installed inventory')
        updated = next_inventory(files, route['changes'])
        if digest_bytes(encoded(updated)) != target_tree:
            raise ValueError('Unexpected target inventory')
        if recovering:
            raise ValueError('Interrupted update')
        prepare(root, txn, route, files, progress)
        progress('apply', 82)
        atomic_write(dirty, b'1')
        for name, _, after in route['changes']:
            path = safe_path(root, name)
            if after is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(safe_path(txn / 'new', name), path)
        progress('trial', 92)
        child = start_trial(target)
        if child is None:
            raise RuntimeError('New version did not acknowledge startup')
        # The trial is running. If commit fails, stop it before restoring DLLs.
        try:
            atomic_write(safe_path(work, 'installed.json'), encoded({'revision': target, 'files': updated}))
        except Exception:
            child.terminate()
            child.wait()
            raise
    except Exception as exc:
        progress('restore', 95)
        if dirty.exists():
            if selected is None:
                raise RuntimeError('Cannot verify interrupted update; repair the installation') from exc
            restore(root, txn, selected[1]['changes'])
        transient = isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EACCES, errno.EBUSY)
        discard(txn)
        # Release backups before recording a low-disk failure. Future checks may retry it.
        try:
            if selected and not transient:
                atomic_write(safe_path(work, 'rejected'), str(selected[0]).encode('ascii'))
            atomic_write(safe_path(work, 'last-error.txt'), str(exc).encode('utf-8'))
        except OSError:
            pass  # Recording diagnostics cannot prevent the restored app from starting.
        return None
    discard(txn)
    progress('done', 100)
    return child

