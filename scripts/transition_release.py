"""One-time compatibility contract for downloaders shipped before 0.7.2."""
import base64
import json
import subprocess

from voxgo.update.patches import EDITIONS, file_hash, load_json, verify_route

TRANSITION = '0.7.2'
HISTORY = {'0.7.0': ['v0.7.1'], '0.7.1': []}


def validate_plan(plan):
    required = {base: {edition: tags for edition in EDITIONS} for base, tags in HISTORY.items()}
    if plan != required:
        raise ValueError('The 0.7.2 transition requires all nine upgrade paths')


def first_revision(product, base, tags):
    """An old base stays on disk even after installation of the new downloader."""
    if product == TRANSITION or base not in HISTORY:
        return 0
    required = HISTORY[base] + ['v' + TRANSITION]
    return len(required) if tags[:len(required)] == required else None


def transition_payloads(indices):
    """Derive the main release allowlist from six signed indices, never a ZIP glob."""
    result = {}
    for version, history in HISTORY.items():
        for edition in EDITIONS:
            name = f'patch-base-v{version}:{edition}-r0.inventory.json'
            base = json.loads(subprocess.check_output(['git', 'show', name]))
            if (base['base'], base['edition'], base['revision']) != (version, edition, 0):
                raise ValueError('Unexpected historical inventory')
            index = load_json(indices / version / f'to-{TRANSITION}' / f'{edition}.json')
            target = len(history) + 1
            for revision in range(target):
                number, route, _ = verify_route(index, base, revision)
                if number != target:
                    raise ValueError('Unexpected transition revision')
                filename = route['sha256'] + '.zip'
                if result.setdefault(filename, route['size']) != route['size']:
                    raise ValueError('Inconsistent transition sizes')
            signed = json.loads(base64.b64decode(index['payload'], validate=True))
            if (signed.get('product_version') != TRANSITION
                    or set(signed['routes']) != {str(r) for r in range(target)}):
                raise ValueError('Unexpected transition routes')
    return result


def main_release_files(out):
    expected = transition_payloads(out / 'indices')
    assets = out / 'assets'
    if {p.name for p in assets.glob('*.zip')} != set(expected):
        raise ValueError('Transition ZIPs differ from the signed routes')
    files = []
    for name, size in sorted(expected.items()):
        path = assets / name
        if path.is_symlink() or path.stat().st_size != size or file_hash(path) != path.stem:
            raise ValueError('Transition ZIP failed verification')
        files.append(path.as_posix())
    return files
