"""Send verified patch assets to the download repository, then read them back.

The temporary branch contains only public payloads and inventories. Its receiver
uses the download repository's own Actions token to create a release there.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voxgo.update.patch_sources import PATCH_REPO, VERSION, repository_for
from voxgo.update.patches import file_hash

CHUNK = 48 * 1024 * 1024
EDITION = r'(?:lite|full|full-cuda)'
ASSET = re.compile(
    rf'[a-f0-9]{{64}}\.zip|{EDITION}\.json|(?:patch-{VERSION}-)?{EDITION}-r[1-9]\d{{0,5}}\.inventory\.json'
)


def prepare_request(tag, assets, checkout):
    match = re.fullmatch(rf'v({VERSION})|patch-v({VERSION})-r[1-9][0-9]{{0,5}}', tag)
    if not match or repository_for(match[1] or match[2]) != PATCH_REPO:
        raise ValueError('Cannot move an existing legacy release to the patch repository')
    files = sorted(assets.iterdir())
    if not files or any(not ASSET.fullmatch(p.name) or p.is_symlink() or not p.is_file() for p in files):
        raise ValueError('Unexpected patch assets')
    folder = checkout / 'incoming'
    folder.mkdir()
    request = {}
    for path in files:
        digest = file_hash(path)
        if path.suffix == '.zip' and path.stem != digest:
            raise ValueError('Patch ZIP does not match its filename')
        # The updater allows larger payloads than a single Git object on GitHub.
        parts = 0
        with path.open('rb') as src:
            while chunk := src.read(CHUNK):
                (folder / f'{path.name}.{parts}').write_bytes(chunk)
                parts += 1
        if not parts:
            raise ValueError('Empty release asset')
        request[path.name] = {'parts': parts, 'sha256': digest}
    (folder / 'request.json').write_text(json.dumps({'tag': tag, 'assets': request}), encoding='utf-8')
    return request


def submit(tag, assets, checkout, *, probe=False):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(checkout), *args], text=True).strip()

    if Path(git('rev-parse', '--show-toplevel')).resolve() != checkout.resolve():
        raise ValueError('A dedicated patch repository checkout is required')
    if git('remote', 'get-url', 'origin').removesuffix('.git') != f'git@github.com:{PATCH_REPO}':
        raise ValueError('Unexpected patch repository')
    if git('status', '--porcelain'):
        raise ValueError('Patch repository checkout must be clean')
    request = prepare_request(tag, assets, checkout)
    branch = ('probe' if probe else 'incoming') + '/' + uuid.uuid4().hex
    git('add', '--', 'incoming')
    git('-c', 'user.name=VoxGo', '-c', 'user.email=release@users.noreply.github.com',
        'commit', '-m', 'Verify patch transfer' if probe else f'Deliver {tag} patch files')
    git('push', 'origin', f'HEAD:refs/heads/{branch}')
    print(f'{PATCH_REPO} transfer {branch}', flush=True)
    return request


def publish(tag, assets, checkout, destination):
    request = submit(tag, assets, checkout)
    deadline = time.monotonic() + 900
    while True:
        result = subprocess.run(['gh', 'release', 'view', tag, '--repo', PATCH_REPO,
                                 '--json', 'tagName,isDraft,assets'], capture_output=True, text=True)
        if result.returncode == 0:
            release = json.loads(result.stdout)
            if release['tagName'] == tag and not release['isDraft']:
                if {entry['name'] for entry in release['assets']} != set(request):
                    raise ValueError('Published patch asset list differs')
                break
        if time.monotonic() >= deadline:
            raise TimeoutError(f'Check the receiver workflow in {PATCH_REPO} for {tag}')
        time.sleep(10)
    subprocess.run(['gh', 'release', 'download', tag, '--repo', PATCH_REPO, '--dir', str(destination)], check=True)
    for name, expected in request.items():
        if file_hash(destination / name) != expected['sha256']:
            raise ValueError(f'Published asset differs: {name}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--checkout', type=Path, default=Path('build/patch-publisher'))
    parser.add_argument('--destination', type=Path, default=Path('build/published-patch'))
    args = parser.parse_args()
    publish(args.tag, args.assets, args.checkout, args.destination)
