"""Sign only the built-in general Base release. Deployment is a separate step."""
import base64
import os
from pathlib import Path
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.asr_catalog import sign
from voxgo.app_info import APP_VERSION
from voxgo.asr import model_catalog as catalog
from voxgo.update.patches import atomic_write, encoded


def preflight_index(key, public=catalog.PUBLIC_KEY):
    pin = catalog.pinned_general()
    data = dict(schema=1, format="whisper-base-ct2-int8", role="general",
                version=pin.version, min_client=APP_VERSION, rollout=0,
                mirrors=pin.mirrors, files=pin.files)
    envelope = sign(data, key)
    release = catalog.verify(envelope, "general", public, APP_VERSION)
    if release.identity != pin.identity or release.rollout != 0:
        raise ValueError("Unexpected preflight ASR catalog")
    return envelope


if __name__ == "__main__":
    key = Ed25519PrivateKey.from_private_bytes(
        base64.b64decode(os.environ.pop("VOXGO_PATCH_SIGNING_KEY"), validate=True))
    index = preflight_index(key)
    directory = Path("build/model-index")
    directory.mkdir(parents=True, exist_ok=True)
    atomic_write(directory / "general.json", encoded(index))
