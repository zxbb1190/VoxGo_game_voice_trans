"""Build inventories and signed, direct-to-target file patches from frozen packages."""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from voxgo.update.patches import (
    APP, MAX_INDEX, MAX_PAYLOAD, METADATA, atomic_write, check_path, digest_bytes, encoded,
    EDITIONS, file_hash, identity, load_json, managed, next_inventory, verify_route,
)


def inventory(root):
    if not (root / APP).is_file() or not (root / '_internal/package-info.json').is_file():
        raise ValueError('Expected a frozen VoxGoApp build with an edition marker')
    files, fixed = {}, {}
    for path in (root / '_internal').rglob('*'):
        check_path(path)
        if path.is_file():
            name = path.relative_to(root).as_posix()
            (files if managed(name) else fixed)[name] = file_hash(path)
    return files, fixed


def snapshot(root, base, revision, public_key):
    edition = load_json(root / '_internal/package-info.json')['package_type']
    identity(base, edition, revision)
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True))
    files, fixed = inventory(root)
    return dict(schema=1, base=base, edition=edition, revision=revision,
                public_key=public_key, files=files, fixed=fixed)


def write_blob(root, changes, out):
    with tempfile.NamedTemporaryFile(dir=out, delete=False) as f:
        tmp = Path(f.name)
    try:
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name, _, after in changes:
                if after:
                    # Normalize ZIP timestamps and permissions so identical editions share a blob.
                    entry = zipfile.ZipInfo(name)
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    with (root / name).open('rb') as src, archive.open(entry, 'w') as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
        size, checksum = tmp.stat().st_size, file_hash(tmp)
        if size > MAX_PAYLOAD or sum((root / n).stat().st_size for n, _, h in changes if h) > MAX_PAYLOAD:
            raise ValueError('Patch exceeds the small-update limit; issue a full release')
        os.replace(tmp, out / (checksum + '.zip'))
        return checksum, size
    finally:
        tmp.unlink(missing_ok=True)


def build(root, sources, target_revision, key, out):
    sources = sorted(sources, key=lambda s: s['revision'])
    if not sources or [s['revision'] for s in sources] != list(range(target_revision)):
        raise ValueError('Provide every published source inventory, beginning with revision 0')
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode('ascii')
    target = snapshot(root, sources[0]['base'], target_revision, public)
    out.mkdir(parents=True, exist_ok=True)
    index = {k: target[k] for k in ('schema', 'base', 'edition', 'revision')}
    index.update(channel='stable', target_tree=digest_bytes(encoded(target['files'])), routes={})
    for source in sources:
        if any(source[k] != target[k] for k in ('schema', 'base', 'edition', 'public_key', 'fixed')):
            raise ValueError('Base version, edition, trust key or protected assets changed; issue a full release')
        old, new = source['files'], target['files']
        changes = [[name, old.get(name), new.get(name)] for name in sorted(old.keys() | new.keys())
                   if old.get(name) != new.get(name)]
        checksum, size = write_blob(root, changes, out)
        index['routes'][str(source['revision'])] = dict(
            source_tree=digest_bytes(encoded(old)), changes=changes, sha256=checksum, size=size)
    message = encoded(index)
    envelope = {'payload': base64.b64encode(message).decode('ascii'),
                'signature': base64.b64encode(key.sign(message)).decode('ascii')}
    if len(encoded(envelope)) > MAX_INDEX:
        raise ValueError('Patch index exceeds the client limit')
    for source in sources:
        verify_route(envelope, source, source['revision'])
    edition = target['edition']
    atomic_write(out / f'{edition}.json', encoded(envelope))
    atomic_write(out / f'{edition}-r{target_revision}.inventory.json', encoded(target))
    return envelope, target


def verify_assets(assets, history, version, revision):
    """Verify an uploaded release against the exact published source inventories."""
    checked_payloads = {}
    for edition in EDITIONS:
        envelope = load_json(assets / f'{edition}.json')
        target = load_json(assets / f'{edition}-r{revision}.inventory.json')
        for r in range(revision):
            source = load_json(history / f'{edition}-r{r}.inventory.json')
            if ((source['base'], source['edition'], source['revision']) != (version, edition, r)
                    or target['revision'] != revision
                    or any(source[k] != target[k] for k in ('base', 'edition', 'public_key', 'fixed'))):
                raise ValueError('Release history identity mismatch')
            number, route, tree = verify_route(envelope, source, r)
            expected = next_inventory(source['files'], route['changes'])
            archive = assets / (route['sha256'] + '.zip')
            if (number != revision or expected != target['files'] or digest_bytes(encoded(expected)) != tree
                    or digest_bytes(encoded(source['files'])) != route['source_tree']
                    or archive.stat().st_size != route['size'] or file_hash(archive) != route['sha256']):
                raise ValueError('Published patch failed readback verification')
            if archive not in checked_payloads:
                members = {}
                with zipfile.ZipFile(archive) as payload:
                    if sum(i.file_size for i in payload.infolist()) > MAX_PAYLOAD:
                        raise ValueError('Oversized published patch')
                    for entry in payload.infolist():
                        if entry.filename in members:
                            raise ValueError('Duplicate published patch entry')
                        with payload.open(entry) as f:
                            digest = hashlib.sha256()
                            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                                digest.update(chunk)
                            members[entry.filename] = digest.hexdigest()
                checked_payloads[archive] = members
            if checked_payloads[archive] != {p: h for p, _, h in route['changes'] if h}:
                raise ValueError('Published patch contents differ from the signed changes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    base = sub.add_parser('base')
    base.add_argument('--version', required=True)
    base.add_argument('--root', type=Path, required=True)
    base.add_argument('--out', type=Path, required=True)
    patch = sub.add_parser('patch')
    patch.add_argument('--root', type=Path, required=True)
    patch.add_argument('--source', type=Path, nargs='+', required=True)
    patch.add_argument('--revision', type=int, required=True)
    patch.add_argument('--out', type=Path, required=True)
    verify = sub.add_parser('verify')
    verify.add_argument('--assets', type=Path, required=True)
    verify.add_argument('--history', type=Path, required=True)
    verify.add_argument('--version', required=True)
    verify.add_argument('--revision', type=int, required=True)
    args = parser.parse_args()
    if args.command == 'base':
        from voxgo.app_info import APP_VERSION
        if args.version != APP_VERSION:
            raise ValueError('Base version must match the frozen application source')
        data = snapshot(args.root, args.version, 0, os.environ['VOXGO_PATCH_PUBLIC_KEY'])
        args.out.mkdir(parents=True, exist_ok=True)
        atomic_write(args.root / METADATA, encoded(data))
        atomic_write(args.out / (data['edition'] + '-r0.inventory.json'), encoded(data))
        packages = subprocess.check_output([sys.executable, '-m', 'pip', 'list', '--format=freeze',
                                            '--disable-pip-version-check'], text=True).splitlines()
        if not all(re.fullmatch(r'[a-zA-Z0-9._+-]+==[a-zA-Z0-9._+!-]+', row) for row in packages):
            raise ValueError('Expected exact package versions')
        atomic_write(args.out / 'patch-requirements.txt', ('\n'.join(packages) + '\n').encode('ascii'))
        atomic_write(args.out / 'patch-python.txt', platform.python_version().encode('ascii'))
    elif args.command == 'verify':
        verify_assets(args.assets, args.history, args.version, args.revision)
    else:
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(
            os.environ['VOXGO_PATCH_SIGNING_KEY'], validate=True))
        build(args.root, [load_json(p) for p in args.source], args.revision, key, args.out)


if __name__ == '__main__':
    main()

