"""Paths shared by the portable application, its launcher and the publisher."""
import sys
from pathlib import Path


PATCH_APP = "_internal/VoxGoApp.exe"


def packaged_root() -> Path:
    """Locate writable settings and caches for both portable layouts."""
    executable = Path(sys.executable).resolve()
    if executable == executable.parent.parent / PATCH_APP:
        return executable.parent.parent
    return executable.parent
