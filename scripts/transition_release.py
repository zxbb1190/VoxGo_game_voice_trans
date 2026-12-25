"""Explicit compatibility releases for downloaders shipped before 0.7.2."""
import base64
import json
import subprocess

from voxgo.update.patches import EDITIONS, file_hash, load_json, verify_route

TRANSITION = '0.7.2'
HISTORY = {'0.7.0': ['v0.7.1'], '0.7.1': []}
BRIDGE = '0.7.3'
BRIDGE_HISTORY = {base: tags + ['v' + TRANSITION] for base, tags in HISTORY.items()}
BRIDGE_HISTORY[TRANSITION] = []


def validate_plan(plan, product=TRANSITION):
    history = BRIDGE_HISTORY if product == BRIDGE else HISTORY
    required = {base: {edition: tags for edition in EDITIONS} for base, tags in history.items()}
    if plan != required:
        if product == BRIDGE:
            raise ValueError('0.7.3 requires all fifteen upgrade paths from 0.7.1 and 0.7.2')
        raise ValueError('The 0.7.2 transition requires all nine upgrade paths')


def first_revision(product, base, tags):
    """An old base stays on disk even after installation of the new downloader."""
    if product == TRANSITION or base not in HISTORY:
        return 0
    required = HISTORY[base] + ['v' + TRANSITION]
    if product == BRIDGE and tags == required:
        # Include the 0.7.1 downloader (r0 on 0.7.1 or r1 on 0.7.0).
        return len(HISTORY[base])
    return len(required) if tags[:len(required)] == required else None


def transition_payloads(indices, product=TRANSITION, *, legacy_only=True):
    """Only ZIPs requested by a legacy client belong on the main release."""
    if product not in (TRANSITION, BRIDGE):
        raise ValueError('Unexpected compatibility release')
    result = {}
    plans = BRIDGE_HISTORY if product == BRIDGE else HISTORY
    for version, history in plans.items():
        for edition in EDITIONS:
            name = f'patch-base-v{version}:{edition}-r0.inventory.json'
            base = json.loads(subprocess.check_output(['git', 'show', name]))
            if (base['base'], base['edition'], base['revision']) != (version, edition, 0):
                raise ValueError('Unexpected historical inventory')
            index = load_json(indices / version / f'to-{product}' / f'{edition}.json')
            target = len(history) + 1
            start = first_revision(product, version, history)
            for revision in range(start, target):
                number, route, _ = verify_route(index, base, revision)
                if number != target:
                    raise ValueError('Unexpected transition revision')
                if legacy_only and (version not in HISTORY or revision > len(HISTORY[version])):
                    continue
                filename = route['sha256'] + '.zip'
                if result.setdefault(filename, route['size']) != route['size']:
                    raise ValueError('Inconsistent transition sizes')
            signed = json.loads(base64.b64decode(index['payload'], validate=True))
            if (signed.get('product_version') != product
                    or set(signed['routes']) != {str(r) for r in range(start, target)}):
                raise ValueError('Unexpected transition routes')
    return result


def main_release_files(out, product=TRANSITION):
    expected = transition_payloads(out / 'indices', product, legacy_only=False)
    legacy = transition_payloads(out / 'indices', product)
    assets = out / 'assets'
    if {p.name for p in assets.glob('*.zip')} != set(expected):
        raise ValueError('Transition ZIPs differ from the signed routes')
    files = []
    for name, size in sorted(expected.items()):
        path = assets / name
        if path.is_symlink() or path.stat().st_size != size or file_hash(path) != path.stem:
            raise ValueError('Transition ZIP failed verification')
        if name in legacy:
            files.append(path.as_posix())
    return files
