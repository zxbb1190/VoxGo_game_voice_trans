"""Build-provided edition; never infer an edition from a directory name."""
import json
import sys
from pathlib import Path

# Source and ordinary builds report through the community intake.
TELEMETRY_ORIGIN = 'https://api.voxgo.cn/community'
TELEMETRY_CREDENTIAL = None


def telemetry_channel():
    return 'official' if TELEMETRY_CREDENTIAL else 'community'


def package_type():
    if not getattr(sys, 'frozen', False):
        return 'source'
    return read_package_type(Path(__file__).resolve().parent.parent / 'package-info.json')


def read_package_type(path: Path):
    try:
        if path.stat().st_size > 1024:
            return 'unknown'
        value = json.loads(path.read_text(encoding='utf-8')).get('package_type')
        return value if value in ('lite', 'full', 'full-cuda') else 'unknown'
    except (OSError, ValueError, AttributeError):
        return 'unknown'
