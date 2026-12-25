"""Build inventories and signed, direct-to-target file patches from frozen packages."""
import argparse
import base64
import hashlib
import json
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


class FullReleaseRequired(ValueError):
    """The two packages cannot share a file-level update."""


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


def fixed_for_upgrade(source, target, product):
    """Full installs keep their verified original Base. Only fresh installs get INT8."""
    old, new = source['fixed'], target['fixed']
    if (old == new or product != '0.7.3' or target['edition'] != 'full'
            or source['base'] not in ('0.7.0', '0.7.1', '0.7.2')):
        return new
    from voxgo.asr.model_catalog import pinned_general

    prefix = '_internal/.models/models--Systran--faster-whisper-base/'
    legacy = {n: h for n, h in old.items() if n.startswith(prefix)}
    # Digest of the five original protected entries in all three archived r0 inventories.
    if digest_bytes(encoded(legacy)) != 'c3441f419bac58ca72b2f8867e864b2a4b6c37856c8270abbf5f214d7884966f':
        return new
    expected = {n: h for n, h in old.items() if n not in legacy}
    expected.update({'_internal/.models/voxgo-asr/general/bundled/' + name: item['sha256']
                     for name, item in pinned_general().files.items()})
    # Any additional change (config, Small, unknown file, etc.) must still fail closed.
    return old if new == expected else new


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
            raise FullReleaseRequired('Patch exceeds the small-update limit; issue a full release')
        os.replace(tmp, out / (checksum + '.zip'))
        return checksum, size
    finally:
        tmp.unlink(missing_ok=True)


def build(root, sources, target_revision, key, out, product_version=None, app_only=False, *, first_revision=0):
    sources = sorted(sources, key=lambda s: s['revision'])
    if not sources or [s['revision'] for s in sources] != list(range(target_revision)):
        raise ValueError('Provide every published source inventory, beginning with revision 0')
    if not 0 <= first_revision < target_revision or (first_revision and not product_version):
        raise ValueError('Invalid minimum source revision')
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode('ascii')
    target = snapshot(root, sources[0]['base'], target_revision, public)
    target['fixed'] = fixed_for_upgrade(sources[0], target, product_version)
    if app_only:
        if product_version:
            raise ValueError('An application-only revision must use the existing product version')
        # Only the embedded Python application is delivered. Keep the published
        # runtime's exact inventory, including platform DLLs from the original CI host.
        if any({k:v for k,v in source['files'].items() if k != APP} !=
               {k:v for k,v in sources[-1]['files'].items() if k != APP} for source in sources[:-1]):
            raise ValueError('Non-application changes in revision history require the full revision builder')
        target['files'] = {**sources[-1]['files'], APP: target['files'][APP]}
    out.mkdir(parents=True, exist_ok=True)
    index = {k: target[k] for k in ('schema', 'base', 'edition', 'revision')}
    if product_version:
        identity(product_version, target['edition'], 0)
        if tuple(map(int, product_version.split('.'))) <= tuple(map(int, target['base'].split('.'))):
            raise ValueError('Expected a newer product version')
        index['product_version'] = target['product_version'] = product_version
    index.update(channel='stable', target_tree=digest_bytes(encoded(target['files'])), routes={})
    for source in sources[first_revision:]:
        if any(source[k] != target[k] for k in ('schema', 'base', 'edition', 'public_key', 'fixed')):
            raise FullReleaseRequired('Base version, edition, trust key or protected assets changed; issue a full release')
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
    for source in sources[first_revision:]:
        verify_route(envelope, source, source['revision'])
    edition = target['edition']
    atomic_write(out / f'{edition}.json', encoded(envelope))
    atomic_write(out / f'{edition}-r{target_revision}.inventory.json', encoded(target))
    return envelope, target


def verify_assets(assets, history, version, revision, product_version=None, editions=EDITIONS, *, first_revision=0):
    """Verify an uploaded release against the exact published source inventories."""
    checked_payloads = {}
    for edition in editions:
        envelope = load_json(assets / f'{edition}.json')
        target = load_json(assets / f'{edition}-r{revision}.inventory.json')
        signed = json.loads(base64.b64decode(envelope['payload'], validate=True))
        if signed.get('product_version') != product_version or target.get('product_version') != product_version:
            raise ValueError('Published target product version differs')
        if not 0 <= first_revision < revision or set(signed['routes']) != {str(r) for r in range(first_revision, revision)}:
            raise ValueError('Unexpected set of source revisions')
        for r in range(first_revision, revision):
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
    patch.add_argument('--app-only', action='store_true', help='Publish only the rebuilt frozen application')
    patch.add_argument('--product-version', help='Public release version for cross-version routes')
    patch.add_argument('--revision', type=int, required=True)
    patch.add_argument('--out', type=Path, required=True)
    verify = sub.add_parser('verify')
    verify.add_argument('--assets', type=Path, required=True)
    verify.add_argument('--history', type=Path, required=True)
    verify.add_argument('--version', required=True)
    verify.add_argument('--product-version')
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
        verify_assets(args.assets, args.history, args.version, args.revision, args.product_version)
    else:
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(
            os.environ['VOXGO_PATCH_SIGNING_KEY'], validate=True))
        if args.product_version:
            from voxgo.app_info import APP_VERSION
            if APP_VERSION != args.product_version:
                raise ValueError('Checkout does not match target product version')
        build(args.root, [load_json(p) for p in args.source], args.revision, key, args.out, args.product_version, args.app_only)


if __name__ == '__main__':
    main()

