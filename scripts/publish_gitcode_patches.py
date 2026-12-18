"""Mirror only verified, content-addressed ZIPs from the patch repository on GitCode."""
import argparse
from functools import partial
import http.client
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.publish_gitcode_release import API_ROOT, PublishError, _api_json, ensure_attachment
from voxgo.update.installer import UpdateInstallError, download_package
from voxgo.update.patch_sources import GITCODE_PATCH_REPO, patch_urls
from voxgo.update.patches import MAX_PAYLOAD, file_hash

REPO_PATH = '/repos/' + GITCODE_PATCH_REPO
RELEASE_API = API_ROOT + REPO_PATH + '/releases'
PATCH_RELEASE_NOTES = """**下载 VoxGo 完整安装包**　[前往官网](https://voxgo.cn/#download) · [前往 GitHub 主仓库下载最新版](https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/latest)

本页仅供 VoxGo 客户端自动更新使用。**请勿手动下载或解压下方的补丁文件。**

已安装 VoxGo？打开 **设置 → 关于 → 检查更新**，按提示操作即可。

---

**Download VoxGo** from the [official website](https://voxgo.cn/en/#download) or the [main GitHub repository](https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/latest).

The files below are for automatic updates only. Do not install them manually. In VoxGo, open **Settings → About → Check for updates**."""


def ensure_repository(token):
    """Bootstrap a separate public mirror only for the intended GitCode owner."""
    if not token:
        raise PublishError('GITCODE_TOKEN is required')
    owner, name = GITCODE_PATCH_REPO.split('/')
    try:
        project = _api_json(REPO_PATH, token, api=API_ROOT)
    except PublishError as exc:
        if 'HTTP 404' not in str(exc):
            raise
        user = _api_json('/user', token, api=API_ROOT)
        if user.get('login') != owner:
            raise PublishError('Unexpected GitCode repository owner')
        project = _api_json('/user/repos', token, api=API_ROOT, method='POST', payload={
            'name': name, 'path': name, 'private': False, 'auto_init': True,
            'description': 'VoxGo 增量更新下载镜像，仅供客户端使用。完整安装包请访问 https://voxgo.cn/',
        })
    if project.get('full_name') != GITCODE_PATCH_REPO or project.get('private'):
        raise PublishError('Expected a public GitCode patch repository')


def _public_head():
    for attempt in range(4):
        result = subprocess.run(
            ['git', '-c', 'credential.helper=', 'ls-remote', 'https://gitcode.com/' + GITCODE_PATCH_REPO + '.git', 'HEAD'],
            capture_output=True, text=True, timeout=30, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'),
        )
        commit = result.stdout.split()[:1]
        if not result.returncode and commit and re.fullmatch('[a-f0-9]{40}', commit[0]):
            return commit[0]
        if attempt < 3:
            time.sleep(5)
    raise PublishError('The GitCode patch repository has no public HEAD')


def _verify_download(url, path):
    # Exercise the same redirects, size ceiling and SHA256 checks as a packaged client.
    size = path.stat().st_size
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / path.name
        for attempt in range(4):
            try:
                download_package(url, path.stem, copy, max_bytes=size, patch=True)
                if copy.stat().st_size != size:
                    raise PublishError('GitCode returned an incomplete patch')
                return
            except (OSError, ValueError, http.client.HTTPException, UpdateInstallError):
                if attempt == 3:
                    raise PublishError(f'GitCode patch verification failed: {path.name}') from None
                time.sleep(5)


def publish(tag, assets, token):
    archives = sorted(assets.glob('*.zip'))
    if not archives:
        raise PublishError('Missing verified patch ZIPs')
    plans = []
    for path in archives:
        urls = patch_urls(tag, path.stem)
        if (len(urls) != 2 or path.is_symlink() or not path.is_file()
                or not 0 < path.stat().st_size <= MAX_PAYLOAD or file_hash(path) != path.stem):
            raise PublishError('Only verified new patch ZIPs are allowed')
        plans.append((path, urls[0]))

    ensure_repository(token)
    api = partial(_api_json, api=RELEASE_API)
    try:
        release = api('/tags/' + tag, token)
    except PublishError as exc:
        if 'HTTP 404' not in str(exc):
            raise
        release = api('', token, method='POST', payload={
            'tag_name': tag, 'name': 'VoxGo ' + tag,
            'body': PATCH_RELEASE_NOTES,
            'target_commitish': _public_head(), 'release_status': 'latest',
        })
    if release.get('tag_name') != tag:
        raise PublishError('GitCode returned a different patch release')
    for path, url in plans:
        # Match the Windows mirror rehearsal for small patches. Larger files stay streamed.
        ensure_attachment(release, path, tag, token, api, buffer_limit=16 * 1024 * 1024)
        _verify_download(url, path)
        print('Verified GitCode patch:', path.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--assets', type=Path, required=True)
    args = parser.parse_args()
    try:
        publish(args.tag, args.assets, os.environ.get('GITCODE_TOKEN', ''))
    except PublishError as exc:
        raise SystemExit(str(exc)) from None
