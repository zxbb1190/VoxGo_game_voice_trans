"""File patch format shared by the Windows launcher, publisher and app."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from voxgo.runtime.paths import PATCH_APP as APP
from voxgo.update.installer import PRESERVE_PATHS, _archive_parts

EDITIONS = ('lite', 'full', 'full-cuda')
MAX_INDEX = 4 * 1024 * 1024
MAX_PAYLOAD = 512 * 1024 * 1024
METADATA = 'patch-base.json'
WORK = '.voxgo-patch'
PROTECTED = {p.casefold() for p in PRESERVE_PATHS} | {'_internal/package-info.json'}


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(tmp, path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


def load_json(path):
    with path.open('rb') as stream:
        raw = stream.read(MAX_INDEX + 1)
    if len(raw) > MAX_INDEX:
        raise ValueError('Update metadata is too large')
    return json.loads(raw)


def check_path(path):
    if path.is_symlink() or (path.exists() and
            getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('Update path contains a link')


def safe_path(root, relative):
    parts = _archive_parts(relative)
    path = root
    check_path(path)
    for part in parts:
        path = path / part
        check_path(path)
    return path


def managed(name):
    parts = _archive_parts(name)
    if '/'.join(parts) != name:
        raise ValueError('Non-canonical patch path')
    folded = name.casefold()
    return name.startswith('_internal/') and not any(
        folded == p or folded.startswith(p + '/') for p in PROTECTED)


def identity(base, edition, revision):
    if (not isinstance(base, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', base)
            or edition not in EDITIONS or type(revision) is not int or not 0 <= revision < 1000000):
        raise ValueError('Invalid patch release identity')
    return base, edition, revision


def is_digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def verify_route(envelope, base, current):
    message = base64.b64decode(envelope['payload'], validate=True)
    key = base64.b64decode(base['public_key'], validate=True)
    Ed25519PublicKey.from_public_bytes(key).verify(
        base64.b64decode(envelope['signature'], validate=True), message)
    index = json.loads(message)
    version, edition, target = identity(index['base'], index['edition'], index['revision'])
    if (index['schema'] != 1 or (version, edition) != (base['base'], base['edition'])
            or index['channel'] != 'stable'):
        raise ValueError('Patch targets another installation')
    if target <= current:
        return None
    route = index['routes'][str(current)]
    if not is_digest(route['sha256']) or not 0 < route['size'] <= MAX_PAYLOAD:
        raise ValueError('Invalid patch payload')
    for tree in (route['source_tree'], index['target_tree']):
        if not is_digest(tree):
            raise ValueError('Invalid patch inventory')
    seen = set()
    for name, before, after in route['changes']:
        if (not managed(name) or name.casefold() in seen or before == after or
                any(h is not None and not is_digest(h) for h in (before, after))):
            raise ValueError('Invalid file change')
        seen.add(name.casefold())
    return target, route, index['target_tree']


def next_inventory(files, changes):
    result = dict(files)
    for name, before, after in changes:
        if result.get(name) != before:
            raise ValueError('Patch does not match source inventory')
        if after is None:
            del result[name]
        else:
            result[name] = after
    if APP not in result or len({k.casefold() for k in result}) != len(result):
        raise ValueError('Invalid target inventory')
    return result

