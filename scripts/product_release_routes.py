"""Prepare optional signed upgrades for a normal vX.Y.Z release and verify its uploaded assets."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.patch_base_archive import restore
from scripts.patch_distribution import publish as distribute
from scripts.revision_release import build, FullReleaseRequired, verify_assets
from scripts.transition_release import BRIDGE, HISTORY, TRANSITION, first_revision, main_release_files, validate_plan
from voxgo.app_info import APP_VERSION
from voxgo.update.patch_sources import PATCH_REPO, VERSION, repository_for
from voxgo.update.patches import EDITIONS, load_json


def load_history(history, base, edition, tags):
    sources = [load_json(history / f'{edition}-r0.inventory.json')]
    for revision, tag in enumerate(tags, 1):
        name = f'{edition}-r{revision}.inventory.json'
        if tag == f'patch-v{base}-r{revision}':
            asset = name
            repository = repository_for(base)
        elif re.fullmatch('v' + VERSION, tag):
            asset = f'patch-{base}-{name}'
            repository = repository_for(tag[1:])
        else:
            raise ValueError(f'Invalid source tag {tag}')
        subprocess.run(['gh', 'release', 'download', tag, '--repo', repository,
                        '-p', asset, '-O', str(history / name)], check=True)
        sources.append(load_json(history / name))
    return sources


def prepare_edition(package, full_zip, history, sources, key, out, product, *, minimum=0):
    base, edition = sources[0]['base'], sources[0]['edition']
    revision = len(sources)
    expected_key = base64.b64encode(key.public_key().public_bytes_raw()).decode('ascii')
    if expected_key != sources[0]['public_key']:
        raise ValueError('Signing key differs from the archived base')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        generated = Path(tmp)
        try:
            envelope, _ = build(package, sources, revision, key, generated, product, first_revision=minimum)
        except FullReleaseRequired as exc:
            print(f'{base}/{edition}: full package required ({exc})')
            return False
        routes = json.loads(base64.b64decode(envelope['payload']))['routes']
        if any(route['size'] >= full_zip.stat().st_size for route in routes.values()):
            print(f'{base}/{edition}: use the smaller full package')
            return False
        verify_assets(generated, history, base, revision, product, editions=(edition,), first_revision=minimum)
        assets = out / 'assets'
        assets.mkdir(exist_ok=True)
        for archive in generated.glob('*.zip'):
            shutil.copyfile(archive, assets / archive.name)
        inventory = f'{edition}-r{revision}.inventory.json'
        shutil.copyfile(generated / inventory, assets / f'patch-{base}-{inventory}')
        index_dir = out / 'indices' / base / f'to-{product}'
        index_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(generated / f'{edition}.json', index_dir / f'{edition}.json')
    return True


def prepare(product, packages, out):
    if APP_VERSION != product or not re.fullmatch(VERSION, product):
        raise ValueError('Checkout and product version must match')
    if repository_for(product) != PATCH_REPO:
        raise ValueError('Legacy releases and their existing routes must remain unchanged')
    plan = Path('docs/releases') / f'v{product}.patch-sources.json'
    if not plan.is_file():
        if product in (TRANSITION, BRIDGE):
            raise ValueError(f'Missing {product} transition plan')
        return
    configuration = json.loads(plan.read_text(encoding='utf-8'))
    if product in (TRANSITION, BRIDGE):
        validate_plan(configuration, product)
    # A fresh staging directory prevents a retried build from publishing a stale route.
    out.mkdir(parents=True, exist_ok=False)
    key = None
    for base, editions in configuration.items():
        if not re.fullmatch(VERSION, base) or not isinstance(editions, dict):
            raise ValueError('Invalid base configuration')
        history = out / 'history' / base
        for edition, tags in editions.items():
            if edition not in EDITIONS or not isinstance(tags, list):
                raise ValueError('Invalid edition configuration')
            minimum = first_revision(product, base, tags)
            if minimum is None or (repository_for(base) != PATCH_REPO and base not in HISTORY):
                print(f'{base}/{edition}: no migrated downloader, use a full package')
                continue
            if key is None:
                key = Ed25519PrivateKey.from_private_bytes(
                    base64.b64decode(os.environ['VOXGO_PATCH_SIGNING_KEY'], validate=True))
            if not history.exists():
                restore(f'refs/tags/patch-base-v{base}', history)
            sources = load_history(history, base, edition, tags)
            package = packages / f'VoxGo-v{product}-{edition}'
            prepared = prepare_edition(package, package.with_name(package.name + '.zip'), history, sources,
                                       key, out, product, minimum=minimum)
            if not prepared and product in (TRANSITION, BRIDGE):
                raise ValueError(f'Missing required transition route for {base}/{edition}')
    if product in (TRANSITION, BRIDGE):
        files = main_release_files(out, product)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
                print('transition_files<<END_FILES', *files, 'END_FILES', sep='\n', file=output)


def publish(product, out, checkout=Path('build/patch-publisher')):
    assets = out / 'assets'
    if not assets.is_dir():
        return
    with tempfile.TemporaryDirectory() as tmp:
        distribute('v' + product, assets, checkout, Path(tmp))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'publish'))
    parser.add_argument('--product', required=True)
    parser.add_argument('--packages', type=Path, default=Path('release'))
    parser.add_argument('--out', type=Path, default=Path('build/product-routes'))
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.product, args.packages, args.out)
    else:
        publish(args.product, args.out)
