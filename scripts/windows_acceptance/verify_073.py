"""Windows, isolated old installations. Exercise the actual shipped launchers and both downloaders."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.transition_release import BRIDGE, BRIDGE_HISTORY, first_revision
from scripts.windows_acceptance.verify_transition import (
    extract, legacy_stage, scenario,
)
from voxgo.app_info import APP_VERSION
from voxgo.update.patch_client import stage
from voxgo.update.patch_sources import patch_urls
from voxgo.update.patches import EDITIONS, METADATA, atomic_write, encoded, load_json


def downloader(legacy, source):
    """Serve exact local bytes, require the old URL or both new URLs in order."""
    def deliver(app, index, assets, version=BRIDGE):
        if version != BRIDGE or source == '0.7.1':
            return legacy(app, index, assets, version)
        calls = []

        def download(url, digest, destination, **kwargs):
            urls = patch_urls('v' + version, digest)
            assert url == urls[len(calls)]
            calls.append(url)
            if len(calls) == 1:
                destination.write_bytes(b'corrupt first mirror')
            else:
                shutil.copyfile(assets / (digest + '.zip'), destination)

        status = stage(app, index, download, product_version=version).status
        if status == 'patch_ready':
            assert len(calls) == 2
        return status
    return deliver


def exercise(args, probe=None):
    assert APP_VERSION == BRIDGE and __debug__
    manifests = {
        v: json.loads(subprocess.check_output(['git', 'show', tag + ':docs/update.json']))
        for v, tag in [('0.7.0', 'v0.7.1'), ('0.7.1', 'v0.7.2')]
    }
    manifests['0.7.2'] = load_json(Path('docs/update.json'))
    assert all(m['latest'] == version for version, m in manifests.items())
    assert not subprocess.check_output(['git', 'diff', 'v0.7.2', '--', 'voxgo/update/patch_client.py'])
    for edition in EDITIONS:
        package = args.packages / f'VoxGo-v{BRIDGE}-{edition}'
        with zipfile.ZipFile(str(package) + '.zip') as archive:
            assert json.loads(archive.read(package.name + '/' + METADATA)) == load_json(package / METADATA)
            assert archive.testzip() is None
        for version, tags in reversed(BRIDGE_HISTORY.items()):
            history = args.routes / 'history' / version
            sources = [load_json(history / f'{edition}-r{r}.inventory.json') for r in range(len(tags) + 1)]
            with tempfile.TemporaryDirectory(dir=args.routes) as tmp:
                scratch = Path(tmp).resolve()
                original, base = extract(args.archives / f'VoxGo-v{version}-{edition}.zip', version, edition,
                                         manifests[version]['sha256_' + edition.replace('-', '_')], scratch)
                if args.test_signing:
                    base = dict(base, public_key=sources[0]['public_key'])
                assert base == sources[0]
                legacy = legacy_stage(scratch)
                for r in range(first_revision(BRIDGE, version, tags), len(sources)):
                    source = tags[r - 1][1:] if r else version
                    print(f'Start {edition} {version} r{r} ({source})', flush=True)
                    with tempfile.TemporaryDirectory(dir=scratch) as work:
                        result = scenario(original, sources, package, args, Path(work), downloader(legacy, source),
                                          r, prior_version=source, model_probe=probe)
                    result.update(source=source, downloader='legacy' if source == '0.7.1' else 'mirror-failover')
                    if probe:
                        result['model'] = probe.result
                    yield result


def run(args, probe=None):
    report = dict(test_signing=args.test_signing, scenarios=[])
    for result in exercise(args, probe):
        report['scenarios'].append(result)
        atomic_write(args.routes / 'acceptance.json', encoded(report))
        print(json.dumps(result), flush=True)
    assert len(report['scenarios']) == 15


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path, default=Path('build/upgrade-source'))
    parser.add_argument('--packages', type=Path, default=Path('release'))
    parser.add_argument('--routes', type=Path, default=Path('build/product-routes'))
    if not __debug__ or APP_VERSION != BRIDGE:
        parser.error('Use a non-optimized interpreter with the 0.7.3 checkout')
    parser.set_defaults(test_signing=False)
    run(parser.parse_args())
