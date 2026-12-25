"""Exercise the nine Windows upgrade paths into the one-time 0.7.2 transition."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.product_release_routes import prepare_edition
from scripts.revision_release import build, inventory
from scripts.windows_acceptance.verify_product_upgrade import (
    close_test_children, extract, launch, preserved, seed,
)
from voxgo.app_info import APP_VERSION
from voxgo.update.patch_client import installed
from voxgo.update.patch_sources import MAIN_REPO
from voxgo.update.patches import (
    APP, EDITIONS, METADATA, WORK, atomic_write, encoded, file_hash, load_json, verify_route,
)


def legacy_stage(scratch):
    """Use the shipped staging logic, including its hard-coded download URL."""
    filename = 'voxgo/update/patch_client.py'
    contents = subprocess.check_output(['git', 'show', f'v0.7.1:{filename}'])
    if (hashlib.sha256(contents).hexdigest() != 'f223f6088e3c563972d80f247378030bf87aa5d6af53683f7b70e2c6a3e12831'
            or contents != subprocess.check_output(['git', 'show', f'v0.7.0:{filename}'])):
        raise ValueError('Unexpected legacy patch client')
    path = scratch / 'legacy.py'
    path.write_bytes(contents)
    stage = runpy.run_path(str(path))['stage']

    def local(app, index, assets, version=APP_VERSION):
        def download(url, digest, destination, **kwargs):
            assert url == f'https://github.com/{MAIN_REPO}/releases/download/v{version}/{digest}.zip'
            source = assets / (digest + '.zip')
            assert file_hash(source) == digest and source.stat().st_size == kwargs['max_bytes']
            shutil.copyfile(source, destination)
        return stage(app, index, download, product_version=version).status
    return local


def with_key(base, key):
    return dict(base, public_key=base64.b64encode(key.public_key().public_bytes_raw()).decode('ascii'))


def clone(source, app):
    # Only link immutable binaries. Settings, transaction files and logs are independent.
    for item in source.iterdir():
        dest = app / item.name
        if item.is_dir():
            copy = os.link if item.name in ('_internal', '_updater') else shutil.copy2
            shutil.copytree(item, dest, copy_function=copy)
        else:
            shutil.copy2(item, dest)


def rollback(source, sources, package, scratch, stage, *, fixed=None):
    app = scratch / '回滚 test'
    app.mkdir()
    clone(source, app)
    key = Ed25519PrivateKey.generate()
    trusted = [with_key(s, key) for s in sources]
    atomic_write(app / METADATA, encoded(trusted[0]))
    target = scratch / 'bad'
    shutil.copytree(package / '_internal', target / '_internal', copy_function=os.link)
    atomic_write(target / APP, b'not an executable')
    atomic_write(target / '_internal/voxgo/mobile/static/app.js', b'bad revision')
    out = scratch / 'fault'
    index, _ = build(target, trusted, len(sources), key, out, APP_VERSION)
    previous = installed(app)
    assert stage(app, index, out) == 'patch_ready'
    try:
        launch(app)
        error = (app / WORK / 'last-error.txt').read_text('utf8')
        assert error.startswith(('[WinError 193]', '[WinError 216]')) or 'did not acknowledge startup' in error, error
        assert installed(app) == previous
        assert (app / WORK / 'rejected').read_text('ascii') == str(len(sources))
        assert stage(app, index, out) == 'patch_repair'
        assert inventory(app) == (previous['files'], fixed if fixed is not None else sources[0]['fixed'])
        preserved(app)
        return error.split(']')[0].lstrip('[') if error.startswith('[') else 'startup timeout'
    finally:
        close_test_children(app)


def scenario(original, sources, package, args, scratch, stage, prior, *,
             prior_version='0.7.1', model_probe=None):
    app = scratch / '升级 test'
    app.mkdir()
    clone(original, app)
    seed(app)
    base = sources[0]
    version, edition = base['base'], base['edition']
    if prior:
        index = load_json(Path('docs/patches') / version / f'to-{prior_version}' / f'{edition}.json')
        assert stage(app, index, args.archives, prior_version) == 'patch_ready'
        try:
            launch(app)
            assert installed(app) == {'revision': prior, 'files': sources[prior]['files']}
            assert inventory(app) == (sources[prior]['files'], base['fixed'])
            preserved(app)
        finally:
            close_test_children(app)
    if args.test_signing:
        # Apply the historical upgrade with its original trust key first.
        atomic_write(app / METADATA, encoded(base))
    assert load_json(app / METADATA) == base
    current = installed(app)
    assert current == {'revision': prior, 'files': sources[prior]['files']}
    index = load_json(args.routes / 'indices' / version / f'to-{APP_VERSION}' / f'{edition}.json')
    revision, route, _ = verify_route(index, base, prior)
    assert revision == len(sources)
    target = load_json(args.routes / 'assets' / f'patch-{version}-{edition}-r{revision}.inventory.json')
    assert target['product_version'] == APP_VERSION and target['public_key'] == base['public_key']
    assert target['fixed'] == base['fixed'] and target['files'] == load_json(package / METADATA)['files']
    fixed = dict(base['fixed'])
    if model_probe:
        extra = model_probe.seed(app, edition)
        assert fixed.keys().isdisjoint(extra)
        fixed.update(extra)
    failure = rollback(app, sources, package, scratch, stage, fixed=fixed)
    protected = [app / name for name in fixed] + [app / 'VoxGo.exe', app / METADATA]
    protected += [p for p in (app / '_updater').rglob('*') if p.is_file()]
    before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in protected}
    try:
        launch(app)
        assert stage(app, index, args.routes / 'assets') == 'patch_ready'
        launch(app)
        assert installed(app) == current and file_hash(app / APP) == current['files'][APP]
        close_test_children(app)
        launch(app)
        assert installed(app) == {'revision': revision, 'files': target['files']}
        assert inventory(app) == (target['files'], fixed)
        assert all((p.stat().st_ino, p.stat().st_mtime_ns) == state for p, state in before.items())
        preserved(app)
        close_test_children(app)
        if model_probe:
            model_probe.restart(app)
        else:
            launch(app)
        assert installed(app)['revision'] == revision
        preserved(app)
    finally:
        close_test_children(app)
    return dict(edition=edition, base=version, source_revision=prior, target_revision=revision,
                product=APP_VERSION, patch_bytes=route['size'], changes=len(route['changes']),
                sha256=route['sha256'], full_bytes=Path(str(package) + '.zip').stat().st_size,
                install=True, launch=True, restart=True, deferred=True, preserved=True,
                rollback=True, injected_failure=failure)


def exercise(args, manifests, key):
    for edition in EDITIONS:
        package = args.packages / f'VoxGo-v{APP_VERSION}-{edition}'
        full_zip = Path(str(package) + '.zip')
        with zipfile.ZipFile(full_zip) as z:
            assert json.loads(z.read(f'{package.name}/{METADATA}')) == load_json(package / METADATA)
            assert z.testzip() is None
        for version, manifest in manifests.items():
            print(f'Checking {edition} from {version}', flush=True)
            with tempfile.TemporaryDirectory(dir=args.routes) as tmp:
                scratch = Path(tmp).resolve()
                stage = legacy_stage(scratch)
                source, base = extract(args.archives / f'VoxGo-v{version}-{edition}.zip', version, edition,
                                       manifest['sha256_' + edition.replace('-', '_')], scratch)
                history = args.routes / 'history' / version
                sources = [base]
                if version == '0.7.0':
                    prior = (args.archives / f'patch-{version}-{edition}-r1.inventory.json' if key
                             else history / f'{edition}-r1.inventory.json')
                    sources.append(load_json(prior))
                if key:
                    history.mkdir(parents=True, exist_ok=True)
                    sources = [with_key(s, key) for s in sources]
                    for r, s in enumerate(sources):
                        atomic_write(history / f'{edition}-r{r}.inventory.json', encoded(s))
                    assert prepare_edition(package, full_zip, history, sources, key, args.routes, APP_VERSION)
                else:
                    assert load_json(package / METADATA)['public_key'] == base['public_key']
                for r in range(len(sources)):
                    with tempfile.TemporaryDirectory(dir=scratch) as work:
                        result = scenario(source, sources, package, args, Path(work), stage, r)
                    print(json.dumps(result), flush=True)
                    yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path, default=Path('build/upgrade-source'))
    parser.add_argument('--packages', type=Path, default=Path('release'))
    parser.add_argument('--routes', type=Path, default=Path('build/product-routes'))
    parser.add_argument('--test-signing', action='store_true', help='Generate isolated local test routes')
    args = parser.parse_args()
    if not __debug__ or APP_VERSION != '0.7.2':
        parser.error('Use a non-optimized interpreter with the 0.7.2 checkout')
    key = None
    if args.test_signing:
        args.routes.mkdir(parents=True, exist_ok=False)
        key = Ed25519PrivateKey.generate()
    manifests = {'0.7.0': json.loads(subprocess.check_output(['git', 'show', 'v0.7.1:docs/update.json'])),
                 '0.7.1': load_json(Path('docs/update.json'))}
    assert all(m['latest'] == version for version, m in manifests.items())
    report = dict(test_signing=args.test_signing, scenarios=[])
    for result in exercise(args, manifests, key):
        report['scenarios'].append(result)
        atomic_write(args.routes / 'acceptance.json', encoded(report))
    assert len(report['scenarios']) == 9


if __name__ == '__main__':
    main()
