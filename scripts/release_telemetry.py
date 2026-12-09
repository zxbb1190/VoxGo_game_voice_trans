"""Release-only credential derivation. Run with isolated, standard-library Python."""
import base64
import hashlib
import hmac
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPOSITORY = 'zxbb1190/VoxGo_game_voice_trans'
REGISTER = 'https://api.voxgo.cn/internal/release-credentials'
CONFIG = 'https://api.voxgo.cn/official/v1/config'
EDITIONS = ('lite', 'full', 'full-cuda')
VERSION = r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)'


class ReleaseError(Exception):
    """Only fixed, non-sensitive messages may be sent to the Actions log."""


def canonical(value):
    return json.dumps(value, separators=(',', ':'), sort_keys=True).encode('ascii')


def derive(version, master, generations):
    if (not re.fullmatch(VERSION, version) or len(version) > 64
            or tuple(map(int, version.split('.'))) < (0, 6, 3)):
        raise ReleaseError('Invalid release version')
    if not re.fullmatch('[0-9a-fA-F]{64}', master) or len(set(master.lower())) == 1:
        raise ReleaseError('Configure VOXGO_TELEMETRY_MASTER_KEY with 32 random bytes encoded as hex')
    try:
        overrides = json.loads(generations or '{}')
    except ValueError:
        raise ReleaseError('Invalid VOXGO_TELEMETRY_GENERATIONS JSON') from None
    if not isinstance(overrides, dict) or any(
            not re.fullmatch(VERSION + r'/(lite|full|full-cuda)', key)
            or type(value) is not int or not 0 <= value <= 999999 for key, value in overrides.items()):
        raise ReleaseError('Invalid VOXGO_TELEMETRY_GENERATIONS mapping')
    entries, credentials = {}, {}
    for edition in EDITIONS:
        build = f'{version}/{edition}'
        generation = overrides.get(build, 0)
        context = f'voxgo/telemetry/v1\0{version}\0{edition}\0{generation}'.encode('ascii')
        raw = hmac.digest(bytes.fromhex(master), context, 'sha256')
        token = base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')
        credentials[edition] = {'build': build, 'token': token}
        entries[edition] = {'generation': generation, 'fingerprint': hashlib.sha256(token.encode('ascii')).hexdigest()}
    return {'version': version, 'editions': entries}, credentials


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def exchange(stage, url, bearer, body=None):
    headers = {'Authorization': 'Bearer ' + bearer, 'Accept': 'application/json'}
    if body is not None:
        headers['Content-Type'] = 'application/json'
    try:
        with build_opener(NoRedirect()).open(Request(url, data=body, headers=headers), timeout=20) as response:
            if response.status != 200:
                raise ReleaseError(f'{stage} failed')
            return json.loads(response.read(32769)), response.headers.get('x-voxgo-build')
    except HTTPError as exc:
        raise ReleaseError(f'{stage} failed (HTTP {exc.code})') from None
    except (OSError, ValueError):
        raise ReleaseError(f'{stage} failed (transport or invalid response)') from None


def register(manifest, env):
    url = env.get('ACTIONS_ID_TOKEN_REQUEST_URL', '')
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not (parsed.hostname or '').endswith('.actions.githubusercontent.com')
            or parsed.username is not None or parsed.fragment or not env.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')):
        raise ReleaseError('GitHub Actions OIDC is unavailable')
    body = canonical(manifest)
    audience = REGISTER + '/' + hashlib.sha256(body).hexdigest()
    url += ('&' if parsed.query else '?') + urlencode({'audience': audience})
    identity, _ = exchange('GitHub OIDC', url, env['ACTIONS_ID_TOKEN_REQUEST_TOKEN'])
    jwt = identity.get('value')
    if not isinstance(jwt, str) or not re.fullmatch(r'[\w.-]+', jwt, flags=re.ASCII):
        raise ReleaseError('Invalid GitHub identity response')
    result, _ = exchange('Credential registration', REGISTER, jwt, body)
    if result.get('registered') != manifest['version']:
        raise ReleaseError('Registration acknowledgement mismatch')


def run(mode, env):
    if (mode not in ('register', 'prepare') or env.get('GITHUB_ACTIONS') != 'true'
            or env.get('GITHUB_REPOSITORY') != REPOSITORY):
        raise ReleaseError('Expected the official release workflow')
    ref = env.get('GITHUB_REF', '')
    version = (env.get('REQUESTED_VERSION') or ref.removeprefix('refs/tags/')).removeprefix('v')
    source = Path(__file__).resolve().parents[1] / 'voxgo/app_info.py'
    refs = {'refs/heads/main', 'refs/tags/v' + version}
    if mode == 'prepare' and env.get('GITHUB_WORKFLOW_REF') == (
            REPOSITORY + '/.github/workflows/publish-patch.yml@' + ref):
        refs.add('refs/heads/release/' + version)
    if (re.findall(r'''^APP_VERSION\s*=\s*["']([^"']+)["']''', source.read_text('utf-8'), re.M) != [version]
            or ref not in refs
            or not (env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
                    or (env.get('GITHUB_EVENT_NAME') == 'push' and ref.startswith('refs/tags/')))):
        raise ReleaseError('Release ref, event or source version mismatch')
    manifest, credentials = derive(version, env.get('VOXGO_TELEMETRY_MASTER_KEY', ''),
                                   env.get('VOXGO_TELEMETRY_GENERATIONS', ''))
    if mode == 'register':
        register(manifest, env)
    for credential in credentials.values():
        _, build = exchange('Official config for ' + credential['build'], CONFIG, credential['token'])
        if build != credential['build']:
            raise ReleaseError('The Worker did not confirm the requested version and edition')
    if mode == 'prepare':
        with open(env['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            for edition, credential in credentials.items():
                print('::add-mask::' + credential['token'], flush=True)
                print(edition.replace('-', '_') + '=' + canonical(credential).decode('ascii'), file=output)
    print(f'Confirmed {version} for Lite, Full and Full-CUDA.')


if __name__ == '__main__':
    try:
        run(sys.argv[1], os.environ)
    except ReleaseError as error:
        sys.exit(str(error))
    except Exception:
        # Do not expose runner URLs, credentials or remote response bodies.
        sys.exit('Unexpected release credential error')
