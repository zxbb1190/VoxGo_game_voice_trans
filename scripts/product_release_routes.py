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
from scripts.revision_release import build, FullReleaseRequired, verify_assets
from voxgo.app_info import APP_VERSION
from voxgo.update.patches import EDITIONS, file_hash, load_json

VERSION = r'[0-9]+\.[0-9]+\.[0-9]+'


def load_history(history, base, edition, tags):
    sources = [load_json(history / f'{edition}-r0.inventory.json')]
    for revision, tag in enumerate(tags, 1):
        name = f'{edition}-r{revision}.inventory.json'
        if tag == f'patch-v{base}-r{revision}':
            asset = name
        elif re.fullmatch('v' + VERSION, tag):
            asset = f'patch-{base}-{name}'
        else:
            raise ValueError(f'Invalid source tag {tag}')
        subprocess.run(['gh', 'release', 'download', tag, '-p', asset, '-O', str(history / name)], check=True)
        sources.append(load_json(history / name))
    return sources


def prepare_edition(package, full_zip, history, sources, key, out, product):
    base, edition = sources[0]['base'], sources[0]['edition']
    revision = len(sources)
    expected_key = base64.b64encode(key.public_key().public_bytes_raw()).decode('ascii')
    if expected_key != sources[0]['public_key']:
        raise ValueError('Signing key differs from the archived base')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        generated = Path(tmp)
        try:
            envelope, _ = build(package, sources, revision, key, generated, product)
        except FullReleaseRequired as exc:
            print(f'{base}/{edition}: full package required ({exc})')
            return False
        routes = json.loads(base64.b64decode(envelope['payload']))['routes']
        if any(route['size'] >= full_zip.stat().st_size for route in routes.values()):
            print(f'{base}/{edition}: use the smaller full package')
            return False
        verify_assets(generated, history, base, revision, product, editions=(edition,))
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
    plan = Path('docs/releases') / f'v{product}.patch-sources.json'
    if not plan.is_file():
        return
    # A fresh staging directory prevents a retried build from publishing a stale route.
    out.mkdir(parents=True, exist_ok=False)
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(os.environ['VOXGO_PATCH_SIGNING_KEY'], validate=True))
    for base, editions in json.loads(plan.read_text(encoding='utf-8')).items():
        if not re.fullmatch(VERSION, base) or not isinstance(editions, dict):
            raise ValueError('Invalid base configuration')
        history = out / 'history' / base
        restore(f'refs/tags/patch-base-v{base}', history)
        for edition, tags in editions.items():
            if edition not in EDITIONS or not isinstance(tags, list):
                raise ValueError('Invalid edition configuration')
            sources = load_history(history, base, edition, tags)
            package = packages / f'VoxGo-v{product}-{edition}'
            prepare_edition(package, package.with_name(package.name + '.zip'), history, sources, key, out, product)


def publish(product, out):
    assets = out / 'assets'
    if not assets.is_dir():
        return
    tag = 'v' + product
    release = json.loads(subprocess.check_output(['gh', 'release', 'view', tag, '--json', 'assets,tagName']))
    if release['tagName'] != tag:
        raise ValueError('Unexpected release')
    existing = {entry['name'] for entry in release['assets']}
    with tempfile.TemporaryDirectory() as tmp:
        for asset in sorted(assets.iterdir()):
            if asset.name not in existing:
                subprocess.run(['gh', 'release', 'upload', tag, str(asset)], check=True)
            downloaded = Path(tmp) / asset.name
            subprocess.run(['gh', 'release', 'download', tag, '-p', asset.name, '-O', str(downloaded)], check=True)
            if file_hash(downloaded) != file_hash(asset):
                raise ValueError(f'Published asset differs: {asset.name}')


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
