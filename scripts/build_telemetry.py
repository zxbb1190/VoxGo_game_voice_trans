"""Prepare the one release credential that belongs in this executable."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def telemetry_hooks(directory, version, edition, environment):
    if environment.get('VOXGO_OFFICIAL_TELEMETRY') != '1':
        return []
    origin = environment.get('VOXGO_OFFICIAL_TELEMETRY_ORIGIN', '')
    parsed = urlsplit(origin)
    if (parsed.scheme != 'https' or parsed.netloc != 'api.voxgo.cn'
            or parsed.path != '/official' or parsed.geturl() != origin or parsed.query or parsed.fragment):
        raise ValueError('Missing or invalid VOXGO_OFFICIAL_TELEMETRY_ORIGIN')
    variable = 'VOXGO_TELEMETRY_' + edition.upper().replace('-', '_')
    try:
        credential = json.loads(environment.get(variable, ''))
        if (not isinstance(credential, dict) or credential.get('build') != f'{version}/{edition}'
                or not isinstance(credential.get('token'), str)
                or not re.fullmatch(r'[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]', credential['token'])):
            raise ValueError
    except ValueError:
        raise ValueError(f'Missing or invalid {variable} for {version}/{edition}') from None

    hook = Path(directory) / 'official_telemetry.py'
    hook.write_text(
        'from voxgo import package_info\n'
        f'package_info.TELEMETRY_ORIGIN = {origin!r}\n'
        f'package_info.TELEMETRY_CREDENTIAL = {credential["token"]!r}\n', encoding='utf-8')
    return [str(hook)]
