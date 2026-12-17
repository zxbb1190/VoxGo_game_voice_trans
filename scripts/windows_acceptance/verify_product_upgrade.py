"""Exercise an official r0 ZIP with a cross-version route in disposable Windows installs."""
import argparse
import base64
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.revision_release import build, inventory
from scripts.windows_acceptance.verify_revision import close_test_children
from voxgo.app_info import APP_VERSION
from voxgo.update.patch_client import installed, stage
from voxgo.update.patches import (
    APP, EDITIONS, METADATA, WORK, atomic_write, encoded, file_hash, load_json, verify_route,
)


def launch(app):
    # The packaged app must stay alive after the launcher has acknowledged Qt startup.
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', HTTPS_PROXY='http://127.0.0.1:1',
               HTTP_PROXY='http://127.0.0.1:1', HF_HUB_OFFLINE='1', VOXGO_SMOKE_CHILD=str(app / APP))
    subprocess.run([str(app / 'VoxGo.exe')], env=env, cwd=app, check=True, timeout=125)
    time.sleep(1)
    cmd = ("$children = @(Get-Process -Name VoxGoApp -ErrorAction SilentlyContinue | "
           "Where-Object { $_.Path -eq $env:VOXGO_SMOKE_CHILD }); "
           "if ($children.Count -ne 1) { exit 1 }")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', cmd],
                   env=env, check=True, timeout=20)
    assert (app / 'app.log').exists()


def seed(app):
    settings = {'update': {'enabled': True, 'last_check_at': time.time()},
                'app': {'setup_completed': False}, 'whisper': {'cpu_threads': 3}}
    atomic_write(app / 'user_settings.json', encoded(settings))
    for name in ('.models', '.translation-models'):
        (app / name).mkdir(exist_ok=True)
    atomic_write(app / '.models' / 'user-cache-test', b'preserve')
    atomic_write(app / '.translation-models' / 'offline-test', b'preserve')


def preserved(app):
    settings = load_json(app / 'user_settings.json')
    assert settings['update']['enabled'] and settings['whisper']['cpu_threads'] == 3
    assert (app / '.models/user-cache-test').read_bytes() == b'preserve'
    assert (app / '.translation-models/offline-test').read_bytes() == b'preserve'


def stage_product(app, index, assets):
    def download(url, digest, destination, **kwargs):
        assert url.endswith(f'/v{APP_VERSION}/{digest}.zip')
        source = assets / (digest + '.zip')
        assert file_hash(source) == digest
        shutil.copyfile(source, destination)
    return stage(app, index, download, product_version=APP_VERSION).status


def verify_rollback(source, base, scratch):
    # Deliberately invalid executable signed solely for this second disposable copy.
    app = scratch / '回滚 rollback'
    shutil.copytree(source, app, copy_function=os.link)
    seed(app)
    key = Ed25519PrivateKey.generate()
    trust = dict(base, public_key=base64.b64encode(key.public_key().public_bytes_raw()).decode())
    atomic_write(app / METADATA, encoded(trust))
    target = scratch / 'bad'
    shutil.copytree(source / '_internal', target / '_internal', copy_function=os.link)
    atomic_write(target / APP, b'not an executable')
    atomic_write(target / '_internal/voxgo/mobile/static/app.js', b'bad revision')
    out = scratch / 'fault'
    index, _ = build(target, [trust], 1, key, out, APP_VERSION)
    assert stage_product(app, index, out) == 'patch_ready'
    try:
        launch(app)
        assert installed(app)['revision'] == 0
        assert (app / WORK / 'rejected').read_text('ascii') == '1'
        assert stage_product(app, index, out) == 'patch_repair'
        # A preparation failure must not be mistaken for a failed trial and rollback.
        error = (app / WORK / 'last-error.txt').read_text('utf8')
        # Windows reports either a bad image (193) or an incompatible machine (216).
        assert error.startswith(('[WinError 193]', '[WinError 216]')) or 'did not acknowledge startup' in error, error
        assert inventory(app) == (base['files'], base['fixed'])
        preserved(app)
    finally:
        close_test_children(app)


def verify_upgrade(source, base, target, index, assets, scratch):
    app = scratch / '升级 upgrade'
    shutil.copytree(source, app, copy_function=os.link)
    seed(app)
    revision, route, _ = verify_route(index, base, 0)
    assert revision == 1 and target['product_version'] == APP_VERSION
    assert target['fixed'] == base['fixed'] and target['public_key'] == base['public_key']
    protected = [app / name for name in base['fixed']] + [app / 'VoxGo.exe', app / METADATA]
    protected += [p for p in (app / '_updater').rglob('*') if p.is_file()]
    before = {f: (f.stat().st_ino, f.stat().st_mtime_ns) for f in protected}
    try:
        launch(app)
        assert stage_product(app, index, assets) == 'patch_ready'
        # A second launch with the old process alive must leave the upgrade pending.
        launch(app)
        assert installed(app)['revision'] == 0 and file_hash(app / APP) == base['files'][APP]
        close_test_children(app)
        launch(app)
        assert installed(app) == {'revision': 1, 'files': target['files']}
        assert inventory(app) == (target['files'], base['fixed'])
        assert all((f.stat().st_ino, f.stat().st_mtime_ns) == original for f, original in before.items())
        preserved(app)
        close_test_children(app)
        launch(app)
        assert installed(app)['revision'] == 1
        preserved(app)
    finally:
        close_test_children(app)
    print(json.dumps(dict(base=base['base'], edition=base['edition'], version=APP_VERSION,
                          patch_bytes=route['size'], changes=len(route['changes']), restart=True,
                          deferred=True, preserved=True, rollback=True)), flush=True)


def extract(archive, version, edition, digest, scratch):
    assert file_hash(archive) == digest
    with zipfile.ZipFile(archive) as z:
        z.extractall(scratch)
    source = scratch / f'VoxGo-v{version}-{edition}'
    base = load_json(source / METADATA)
    assert (base['base'], base['edition'], base['revision']) == (version, edition, 0)
    assert inventory(source) == (base['files'], base['fixed'])
    return source, base


def restore_runtime(archive, version, digest, root):
    """Reuse the verified base assets in a clean release checkout, without touching user data."""
    if file_hash(archive) != digest:
        raise ValueError('Full-CUDA archive differs from the published digest')
    prefix = f'VoxGo-v{version}-full-cuda/'
    with zipfile.ZipFile(archive) as z:
        base = json.loads(z.read(prefix + METADATA))
        if (base['base'], base['edition'], base['revision']) != (version, 'full-cuda', 0):
            raise ValueError('Wrong runtime source')
        for name, expected in base['fixed'].items():
            if not name.startswith(('_internal/.models/', '_internal/runtime/cuda/')):
                continue
            parts = PurePosixPath(name).parts[1:]
            if any(part == '..' or ':' in part or '\\' in part for part in parts):
                raise ValueError('Invalid asset path')
            target = root.joinpath(*parts)
            if not target.resolve().is_relative_to(root.resolve()):
                raise ValueError('Asset outside checkout')
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(prefix + name) as src, target.open('xb') as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            if file_hash(target) != expected:
                raise ValueError(f'Unexpected asset digest for {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--edition', choices=EDITIONS, required=True)
    parser.add_argument('--routes', type=Path, default=Path('build/product-routes'))
    parser.add_argument('--manifest', type=Path, default=Path('docs/update.json'))
    parser.add_argument('--restore-runtime', action='store_true')
    args = parser.parse_args()
    manifest, edition = load_json(args.manifest), args.edition
    version = manifest['latest']
    if args.restore_runtime:
        if edition != 'full-cuda':
            parser.error('Only the Full-CUDA archive contains all protected assets')
        restore_runtime(args.archive, version, manifest['sha256_full_cuda'], Path.cwd())
        return
    directory = args.routes / 'indices' / version / f'to-{APP_VERSION}'
    index = load_json(directory / f'{edition}.json')
    assets = args.routes / 'assets'
    target = load_json(assets / f'patch-{version}-{edition}-r1.inventory.json')
    with tempfile.TemporaryDirectory(prefix='vg-') as tmp:
        # Windows TEMP can contain an 8.3 alias (RUNNER~1). Get-Process returns
        # the long path, which must match for both startup checks and teardown.
        scratch = Path(tmp).resolve()
        source, base = extract(args.archive, version, edition, manifest['sha256_' + edition.replace('-', '_')], scratch)
        verify_rollback(source, base, scratch)
        verify_upgrade(source, base, target, index, assets, scratch)


if __name__ == '__main__':
    main()
