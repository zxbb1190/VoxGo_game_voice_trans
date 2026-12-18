"""Pinned download origins shared by the updater and the release jobs."""
import re

MAIN_REPO = 'zxbb1190/VoxGo_game_voice_trans'
PATCH_REPO = 'zxbb1190/VoxGo-patches'
GITCODE_PATCH_REPO = 'zxbb1190/VoxGo-patches'
LAST_LEGACY = (0, 7, 1)
VERSION = r'[0-9]+\.[0-9]+\.[0-9]+'


def repository_for(version):
    if not re.fullmatch(VERSION, version):
        raise ValueError('Invalid patch version')
    return MAIN_REPO if tuple(map(int, version.split('.'))) <= LAST_LEGACY else PATCH_REPO


def patch_urls(tag, digest):
    """Pinned, ordered origins. Neither the manifest nor the index supplies a URL."""
    product = re.fullmatch(rf'v({VERSION})', tag)
    revision = re.fullmatch(rf'patch-v({VERSION})-r[1-9][0-9]{{0,5}}', tag)
    if not (product or revision) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Invalid patch download identity')
    repo = repository_for((product or revision).group(1))
    path = f'releases/download/{tag}/{digest}.zip'
    github = f'https://github.com/{repo}/{path}'
    if repo == MAIN_REPO:
        return (github,)
    return (f'https://gitcode.com/{GITCODE_PATCH_REPO}/{path}', github)
