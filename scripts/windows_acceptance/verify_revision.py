"""Exercise a real built launcher and packaged Qt startup in disposable Windows installs."""
import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.revision_release import build, snapshot
from voxgo.app_info import APP_VERSION
from voxgo.update.patch_client import installed, stage
from voxgo.update.patches import APP, METADATA, WORK, atomic_write, encoded, file_hash, verify_route


def close_test_children(root):
    # Match only the executable inside this disposable installation.
    cmd = ("Get-Process -Name VoxGoApp -ErrorAction SilentlyContinue | "
           "Where-Object { $_.Path -eq $env:VOXGO_SMOKE_CHILD } | "
           "ForEach-Object { $_.Kill(); $null = $_.WaitForExit(15000) }")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', cmd],
                   env=dict(os.environ, VOXGO_SMOKE_CHILD=str(root / APP)), timeout=25)


def run(source, launcher, directory, edition):
    app = directory / '游戏 安装'
    app.mkdir()
    shutil.copytree(source / '_internal', app / '_internal', copy_function=os.link)
    for name in ('VoxGo.exe', '_updater'):
        dst = app / name
        if not dst.exists():
            src = (source / name) if (source / name).exists() else (launcher / name)
            if src.is_dir():
                shutil.copytree(src, dst, copy_function=os.link)
            else:
                os.link(src, dst)
    key = Ed25519PrivateKey.generate()
    base = snapshot(app, APP_VERSION, 0, base64.b64encode(key.public_key().public_bytes_raw()).decode())
    assert base['edition'] == edition, (base['edition'], edition)
    atomic_write(app / METADATA, encoded(base))
    # Disable actual network access while preserving automatic patch preference.
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', HTTPS_PROXY='http://127.0.0.1:1',
               HTTP_PROXY='http://127.0.0.1:1', HF_HUB_OFFLINE='1')
    atomic_write(app / 'user_settings.json', encoded({'update': {'enabled': True, 'last_check_at': time.time()},
                                                      'app': {'setup_completed': False}}))
    cache = app / '.models/user-cache-test'
    cache.parent.mkdir(exist_ok=True)
    atomic_write(cache, b'local-cache')
    target = directory / 'target'
    # Only app files are input to a patch, except immutable model/CUDA hashes.
    target.mkdir()
    shutil.copytree(source / '_internal', target / '_internal', copy_function=os.link)
    resource = '_internal/voxgo/mobile/static/styles.css'
    # Give r0 a distinct, runnable PyInstaller image. r2 installs the exact shipped EXE.
    atomic_write(app / APP, (source / APP).read_bytes() + b'VoxGo smoke baseline')
    atomic_write(app / resource, b'/* damaged styles in the smoke-test baseline */')
    base = snapshot(app, APP_VERSION, 0, base['public_key'])
    atomic_write(app / METADATA, encoded(base))
    out = directory / 'blobs'
    _, rev1 = build(target, [base], 1, key, out)
    (target / '_internal/voxgo/mobile/static/revision-smoke.txt').write_bytes(b'second revision')
    index, rev2 = build(target, [base, rev1], 2, key, out)
    pinned = [p for p in (app / '_internal/.models').glob('**/model.bin')]
    cuda = app / '_internal/runtime/cuda'
    pinned.extend(cuda.glob('*.dll'))
    if edition != 'lite':
        assert any(p.name == 'model.bin' for p in pinned)
    if edition == 'full-cuda':
        assert any(p.suffix == '.dll' for p in pinned)
    before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in pinned}
    def download(url, digest, destination, **kwargs):
        shutil.copyfile(out / (digest + '.zip'), destination)
    def launch(separate_temp=False):
        child_env = env
        if separate_temp:
            other_temp = directory / 'another-temp'
            other_temp.mkdir(exist_ok=True)
            child_env = dict(env, TMP=str(other_temp), TEMP=str(other_temp))
        handle = subprocess.Popen([str(app / 'VoxGo.exe')], cwd=app, env=child_env)
        try:
            if handle.wait(timeout=110):
                raise AssertionError('Launcher failed')
        except subprocess.TimeoutExpired:
            handle.kill()
            handle.wait()
            raise
    try:
        subprocess.run([str(app / 'VoxGo.exe'), '--help'], env=env, cwd=app, check=True, timeout=40)
        launch()
        stage(app, index, download)
        launch(separate_temp=True)
        assert installed(app)['revision'] == 0, 'Patched a running installation'
        close_test_children(app)
        launch()
        assert installed(app)['revision'] == 2, (app / WORK / 'last-error.txt').read_text()
        assert file_hash(app / APP) == file_hash(source / APP)
        assert file_hash(app / resource) == file_hash(target / resource)
        assert [p.name for p in app.glob('*.exe')] == ['VoxGo.exe']
        assert (app / 'app.log').is_file() and not (app / '_internal/app.log').exists()
        assert cache.read_bytes() == b'local-cache'
        close_test_children(app)
        atomic_write(target / APP, b'invalid Windows executable')
        bad, _ = build(target, [base, rev1, rev2], 3, key, out)
        stage(app, bad, download)
        launch()
        assert installed(app)['revision'] == 2 and file_hash(app / APP) == rev2['files'][APP]
        assert stage(app, bad, download).status == 'patch_repair'
        assert cache.read_bytes() == b'local-cache'
        assert all((p.stat().st_ino, p.stat().st_mtime_ns) == values for p, values in before.items())
        assert json.loads((app / 'user_settings.json').read_bytes())['update']['enabled']
        print(json.dumps({'edition':base['edition'], 'patch_bytes':verify_route(index, base, 0)[1]['size'], 'healthy_ui_revision':2, 'rejected_revision':3, 'retained_model_cuda_files':len(before),
                         'running_instance_deferred':True, 'cache_preserved':True}))
    finally:
        close_test_children(app)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--launcher', type=Path, required=True)
    p.add_argument('--edition', choices=('lite', 'full', 'full-cuda'), required=True)
    opts = p.parse_args()
    with tempfile.TemporaryDirectory(dir=opts.source.resolve().parent, prefix='revision-test-') as folder:
        run(opts.source.resolve(), opts.launcher.resolve(), Path(folder), opts.edition)

