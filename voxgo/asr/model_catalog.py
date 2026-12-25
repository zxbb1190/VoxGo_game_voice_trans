"""Signed CPU Base releases. Neither mirror decides which bytes are trusted."""
import base64
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from loguru import logger

from voxgo import network
from voxgo.app_info import APP_VERSION, USER_AGENT
from voxgo.update.patches import encoded, file_hash, is_digest, safe_path

# Same trust anchor as the signed 0.7.2 portable releases. Model signatures use
# a separate context so a patch envelope can never serve as a model catalog.
PUBLIC_KEY = "QRlpOPXslRSwUNnZbcCtzD4lZgSg+g9ONVWbJ891dvo="
CONTEXT = b"VoxGo/ASR/CT2/v1\x00"
INDEX_ROOT = "https://voxgo.cn/models/asr"
SOURCES = {"modelscope": "https://modelscope.cn/models", "huggingface": "https://huggingface.co"}
FILES = {
    "general": ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin"),
}
INDEX_LIMIT = 16384
MAX_SIZE = 128 * 1024 * 1024


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(0|[1-9]\d{0,5})(\.(0|[1-9]\d{0,5})){2}", value, re.ASCII):
        raise ValueError("Invalid model version")
    return tuple(map(int, value.split(".")))


@dataclass(frozen=True)
class Release:
    role: str
    version: str
    files: dict
    mirrors: dict
    envelope: dict
    rollout: int

    @property
    def size(self):
        return sum(info["size"] for info in self.files.values())

    @property
    def identity(self):
        return hashlib.sha256(encoded(self.files)).hexdigest()

    def urls(self, source, endpoint=""):
        order = ["modelscope", "huggingface"]
        if source in ("huggingface", "custom_hf_endpoint"):
            order.reverse()
        if source == "custom_hf_endpoint" and endpoint:
            parsed = urlsplit(endpoint)
            if parsed.scheme == "https" and parsed.hostname and not (parsed.username or parsed.query or parsed.fragment):
                order.insert(0, "custom")
        for name in order:
            mirror = self.mirrors["huggingface" if name == "custom" else name]
            host = endpoint.rstrip("/") if name == "custom" else SOURCES[name]
            yield name, f"{host}/{mirror['repo']}/resolve/{mirror['revision']}/{self.role}/"


def pinned_general():
    """Immutable first install. Only the client can define this local cache marker.

    Mirrors and file digests come from the published general-v1.0.0 release.
    Network catalogs always go through verify(), including later updates.
    """
    files = {
        "config.json": dict(size=2309, sha256="56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"),
        "tokenizer.json": dict(size=2203239, sha256="fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
        "vocabulary.txt": dict(size=459861, sha256="34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
        "model.bin": dict(size=75104236, sha256="7f8d1e54098026fd0449dabb8fa0effd4db50964fb4cc73b0b87abd87dc1c943"),
    }
    mirrors = {
        "modelscope": dict(repo="zxman5233/voxgo-whisper-base-ct2", revision="general-v1.0.0"),
        "huggingface": dict(repo="zxbb1190/voxgo-whisper-base-ct2", revision="60ba2b9b2c26e7fc8fd0437760d33c1627f76823"),
    }
    return Release("general", "1.0.0", files, mirrors, {"builtin": "general-v1.0.0"}, 100)


def verify(envelope, role, key=PUBLIC_KEY, client=APP_VERSION):
    if set(envelope) != {"payload", "signature"} or len(encoded(envelope)) > INDEX_LIMIT:
        raise ValueError("Invalid model envelope")
    payload = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signature"], validate=True)
    Ed25519PublicKey.from_public_bytes(base64.b64decode(key, validate=True)).verify(signature, CONTEXT + payload)
    data = json.loads(payload)
    if (role not in FILES or data["role"] != role or data["schema"] != 1 or data["format"] != "whisper-base-ct2-int8"
            or version(data["min_client"]) > version(client.split("-")[0])):
        raise ValueError("Model not compatible with this client")
    version(data["version"])
    if type(data["rollout"]) is not int or not 0 <= data["rollout"] <= 100:
        raise ValueError("Invalid rollout")
    if set(data["mirrors"]) != set(SOURCES) or set(data["files"]) != set(FILES[role]):
        raise ValueError("Incomplete model")
    for mirror in data["mirrors"].values():
        if (not re.fullmatch(r"[\w-]+/[\w.-]+", mirror["repo"], re.ASCII) or ".." in mirror["repo"]
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,100}", mirror["revision"])
                or mirror["revision"] in ("master", "main", "latest") or ".." in mirror["revision"]):
            raise ValueError("Invalid mirror or revision")
    result = Release(role, data["version"], data["files"], data["mirrors"], envelope, data["rollout"])
    for item in result.files.values():
        if type(item["size"]) is not int or item["size"] <= 0 or not is_digest(item["sha256"]):
            raise ValueError("Invalid model file")
    if result.size > MAX_SIZE:
        raise ValueError("Oversized model")
    return result


class _SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Insecure model redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, timeout):
    if urlsplit(url).scheme != "https":
        raise ValueError("HTTPS required")
    return network.build_opener(_SecureRedirect()).open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)


def latest(role, key=PUBLIC_KEY):
    if role not in FILES:
        raise ValueError("Unknown ASR role")
    with fetch(f"{INDEX_ROOT}/{role}.json", 5) as stream:
        raw = stream.read(INDEX_LIMIT + 1)
    if len(raw) > INDEX_LIMIT:
        raise ValueError("Oversized model catalog")
    return verify(json.loads(raw), role, key)


def validate(folder, release):
    # Reject extra (unsigned) configs the native loader might pick up.
    if {file.name for file in folder.iterdir()} != set(release.files):
        raise ValueError("Unexpected files in model directory")
    for name, info in release.files.items():
        path = safe_path(folder, name)
        if not path.is_file() or path.stat().st_size != info["size"] or file_hash(path) != info["sha256"]:
            raise ValueError("Model file mismatch: " + name)


def download(parent, release, source, endpoint, progress, cancelled, *, origins=None):
    """Stage each mirror separately. No unverified file enters the live tree."""
    if shutil.disk_usage(parent).free < release.size + 16 * 1024 * 1024:
        raise OSError("Not enough space for speech model")
    for mirror, base in (release.urls(source, endpoint) if origins is None else origins):
        if cancelled():
            raise InterruptedError()
        try:
            with tempfile.TemporaryDirectory(dir=parent, prefix=".stage-") as temp:
                done = 0
                progress(mirror, done, release.size)
                for name in FILES[release.role]:
                    if cancelled():
                        raise InterruptedError()
                    item = release.files[name]
                    digest = hashlib.sha256()
                    count = 0
                    with fetch(base + name, 20) as stream, (Path(temp) / name).open("xb") as out:
                        while chunk := stream.read(256 * 1024):
                            if cancelled():
                                raise InterruptedError()
                            count += len(chunk)
                            if count > item["size"]:
                                raise ValueError("Oversized model file")
                            digest.update(chunk)
                            out.write(chunk)
                            progress(mirror, done + count, release.size)
                    if count != item["size"] or digest.hexdigest() != item["sha256"]:
                        raise ValueError("Model checksum mismatch")
                    done += count
                if cancelled():
                    raise InterruptedError()
                # A unique directory lets repair replace even an in-use/corrupt copy.
                target = safe_path(parent, "files-" + Path(temp).name.removeprefix(".stage-"))
                Path(temp).rename(target)
                return target
        except InterruptedError:
            raise
        except Exception as error:
            logger.warning("ASR {} mirror {} failed ({})", release.role, mirror, type(error).__name__)
    raise OSError("No valid model mirror")
