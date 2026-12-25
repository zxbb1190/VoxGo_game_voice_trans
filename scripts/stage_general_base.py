"""Prepare only the pinned CPU Base for a future Full distribution."""
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voxgo.asr import model_catalog as catalog


def stage_general(source: Path, destination: Path):
    """Use verified local files if present, otherwise fetch the exact public release."""
    release = catalog.pinned_general()
    destination.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        if not source.exists():
            source = catalog.download(Path(temp), release, "modelscope", "", lambda *_: None, lambda: False)
        catalog.validate(source, release)
        for name in release.files:
            shutil.copyfile(source / name, destination / name)
    catalog.validate(destination, release)
