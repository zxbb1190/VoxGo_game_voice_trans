"""Build an isolated unsigned Windows Full preview. No tag, feed, signing or upload."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from voxgo.app_info import TRIAL_VERSION as APP_VERSION
from voxgo.translation.local_models import (
    DEFAULT_LOCAL_MODEL,
    LOCAL_MODELS,
    is_model_ready,
)
from scripts.archive_portable import archive_directory


def extract_models(dst):
    # Use the immutable, verified 0.7.2 package. Do not change development caches.
    archive = ROOT / "release/publication-v0.7.2/official/VoxGo-v0.7.2-full.zip"
    digest = hashlib.sha256()
    with archive.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    if (
        digest.hexdigest()
        != "4bed57899584b6f5a6fc0cc99bb7bd6b6cb6c681285dc85a7d800fa7ead7fef7"
    ):
        raise ValueError("Unexpected baseline archive")
    cache = dst / "stock"
    with zipfile.ZipFile(archive) as z:
        for member in z.namelist():
            if member.startswith("VoxGo-v0.7.2-full/_internal/.models/models--Systran--faster-whisper-small/"):
                z.extract(member, cache)
    return (cache / "VoxGo-v0.7.2-full/_internal/.models").resolve(strict=True)


def configure_trial(config: Path):
    settings = json.loads(config.read_text("utf8"))
    if settings != json.loads((ROOT / "config.example.json").read_text("utf8")):
        raise ValueError("Unexpected configuration in trial")
    settings["translation"].update(
        provider="local", game_scene="general", api_key=""
    )
    # Keep the preview off the app update channel. Inherit normal ASR defaults.
    settings.setdefault("update", {})["enabled"] = False
    config.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf8"
    )


def build(output):
    if "-beta." not in APP_VERSION:
        raise ValueError("Trial versions only")
    dst = output.resolve()
    dst.mkdir(parents=True, exist_ok=False)
    if not is_model_ready():
        raise ValueError("Both pinned OPUS directions must be ready")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("VOXGO_")}
    env.update(INCLUDE_MODEL="1", INCLUDE_CUDA_RUNTIME="0", VOXGO_PATCH_BUILD="0")
    env["VOXGO_TRIAL_MODEL_CACHE"] = str(extract_models(dst))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--distpath",
            str(dst / "dist"),
            "--workpath",
            str(dst / "work"),
            "VoxGo.spec",
        ],
        env=env,
        cwd=ROOT,
        check=True,
    )
    app = dst / "dist" / "VoxGo"
    internal = app / "_internal"
    configure_trial(internal / "config.json")
    from voxgo.asr import model_catalog

    model_catalog.validate(internal / ".models/voxgo-asr/general/bundled", model_catalog.pinned_general())
    for direction in LOCAL_MODELS[DEFAULT_LOCAL_MODEL].directions:
        rel = Path(".translation-models") / DEFAULT_LOCAL_MODEL / direction.direction
        (app / rel).mkdir(parents=True)
        for file in direction.files:
            shutil.copyfile(ROOT / rel / file.name, app / rel / file.name)
    if not is_model_ready(root=app / ".translation-models"):
        raise ValueError("Packaged OPUS checksum mismatch")
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE.txt")
    shutil.copyfile(ROOT / "docs" / "game-trial.md", app / "试用说明.md")
    archive = dst / f"VoxGo-v{APP_VERSION}-windows-x64-full.zip"
    archive_directory(app, archive)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    archive.with_suffix(".sha256").write_text(
        f"{digest.hexdigest()}  {archive.name}\n", encoding="ascii"
    )
    print(archive, digest.hexdigest(), archive.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
