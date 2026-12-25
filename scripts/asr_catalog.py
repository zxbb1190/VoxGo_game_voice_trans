"""Prepare a signed VoxGo model index. This command never uploads files."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voxgo.asr import model_catalog as catalog
from voxgo.update.patches import encoded, file_hash, atomic_write, safe_path


def describe(folder, role, version, mirrors, minimum="0.7.2", rollout=100):
    files = {}
    for name in catalog.FILES[role]:
        path = safe_path(folder, name)
        files[name] = dict(sha256=file_hash(path), size=path.stat().st_size)
    return dict(schema=1, format="whisper-base-ct2-int8", role=role, version=version,
                min_client=minimum, rollout=rollout, mirrors=mirrors, files=files)


def sign(data, key):
    payload = encoded(data)
    return {"payload": base64.b64encode(payload).decode("ascii"),
            "signature": base64.b64encode(key.sign(catalog.CONTEXT + payload)).decode("ascii")}


def verify_mirrors(release):
    """Fail without signing a production index if either origin is not ready."""
    for source, base in release.urls("modelscope"):
        with tempfile.TemporaryDirectory() as tmp:
            # Deliberately isolate this origin. A working fallback cannot mask a bad upload.
            path = catalog.download(Path(tmp), release, source, "", lambda *_: None,
                                    lambda: False, origins=[(source, base)])
            catalog.validate(path, release)
            print(f"{source} OK ({release.size} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=list(catalog.FILES))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--min-client", required=True)
    parser.add_argument("--rollout", type=int, default=100)
    for source in catalog.SOURCES:
        parser.add_argument("--" + source, nargs=2, required=True, metavar=("REPO", "REVISION"))
    parser.add_argument("--sign-to", type=Path, help="Requires the release signing key in the environment")
    parser.add_argument("--verify-mirrors", action="store_true", help="Read and verify both remote copies")
    args = parser.parse_args()
    mirrors = {s: dict(zip(("repo", "revision"), getattr(args, s))) for s in catalog.SOURCES}
    data = describe(args.folder, args.role, args.version, mirrors, args.min_client, args.rollout)
    if args.sign_to:
        key = Ed25519PrivateKey.from_private_bytes(
            base64.b64decode(os.environ["VOXGO_PATCH_SIGNING_KEY"], validate=True))
        public = catalog.PUBLIC_KEY
    else:
        key = Ed25519PrivateKey.generate()
        public = base64.b64encode(key.public_key().public_bytes_raw()).decode("ascii")
    envelope = sign(data, key)
    release = catalog.verify(envelope, args.role, public, args.min_client)
    catalog.validate(args.folder, release)
    print(json.dumps(data, indent=2))
    if args.verify_mirrors:
        verify_mirrors(release)
    if args.sign_to:
        args.sign_to.mkdir(parents=True, exist_ok=True)
        atomic_write(args.sign_to / (args.role + ".json"), encoded(envelope))


if __name__ == "__main__":
    main()
