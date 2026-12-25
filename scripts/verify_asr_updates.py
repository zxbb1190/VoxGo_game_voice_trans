"""Run real signed downloads and native CPU decoding offline, without packaging.

Supply the 0.7.2 Base and current general INT8 directories. The repository's
English sample is decoded in general, MOBA and FPS modes. All servers,
signing keys, caches and fault injections are local to the test.
"""
import argparse
import base64
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import ssl
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import urllib.request
import wave

import numpy as np
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.asr_catalog import describe, sign
from scripts.stage_general_base import stage_general
from voxgo import network
from voxgo.asr import model_catalog as catalog
from voxgo.asr.whisper_engine import SpeechRecognizer
from voxgo.config.loader import load_config
from voxgo.config.manager import RuntimeSettings
from voxgo.update.patches import encoded, file_hash


def tls(temp):
    key = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(issuer).issuer_name(issuer)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
            .sign(key, hashes.SHA256()))
    pem = temp / "localhost.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    secret = temp / "local.key"
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(pem, secret)
    return server, ssl.create_default_context(cafile=str(pem))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stock", "general"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    events = []
    requests = []
    key = ed25519.Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode()
    catalog.validate(args.general, catalog.pinned_general())
    sample = Path(__file__).resolve().parents[1] / "assets/speech-samples/en.wav"
    with wave.open(str(sample)) as stream:
        assert stream.getparams()[:3] == (1, 2, 16000)
        pcm = stream.readframes(stream.getnframes())
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as scope:
        root = Path(tmp)
        server_ctx, client_ctx = tls(root)
        release = threading.Event()
        reached = threading.Event()
        blocked = False

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(root / "web"), **kw)

            def do_GET(self):
                requests.append([self.server.label, self.path])
                if self.server.label == "modelscope" and self.path.endswith("/general/model.bin"):
                    self.send_error(503)
                    return
                if blocked and self.path.endswith("/general/model.bin"):
                    reached.set()
                    release.wait(15)
                super().do_GET()

            def log_message(self, *args):
                pass

        def serve(label):
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.label = label
            server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            scope.callback(server.server_close)
            scope.callback(server.shutdown)
            return f"https://localhost:{server.server_port}"

        mirrors = {s: serve(s) for s in catalog.SOURCES}
        scope.enter_context(patch.dict(catalog.SOURCES, mirrors))
        scope.enter_context(patch.object(catalog, "INDEX_ROOT", serve("index")))
        opener = network.build_opener
        scope.enter_context(patch.object(network, "build_opener", lambda *a: opener(
            *a, urllib.request.HTTPSHandler(context=client_ctx))))
        web = root / "web"

        def publish(role, version):
            rev = role + "-v" + version
            folder = web / "lab/asr/resolve" / rev / role
            folder.mkdir(parents=True)
            for name in catalog.FILES[role]:
                shutil.copyfile(getattr(args, role) / name, folder / name)
            if version != "1.0.0":
                # Test a new file identity, not a new set of trained weights.
                with (folder / "config.json").open("ab") as f:
                    f.write(b" " * int(version.split(".")[1]))
            data = describe(folder, role, version, {s: dict(repo="lab/asr", revision=rev) for s in mirrors})
            (web / (role + ".json")).write_bytes(encoded(sign(data, key)))

        publish("general", "1.0.0")
        # Serve the real pinned revision layout, including the HF commit ID.
        for mirror in catalog.pinned_general().mirrors.values():
            target = web / mirror["repo"] / "resolve" / mirror["revision"] / "general"
            shutil.copytree(args.general, target)
        config = load_config(str(Path(__file__).resolve().parents[1] / "config.example.json"))
        config.translation.provider, config.translation.game_scene = "local", "LoL"
        config.translation.source_lang, config.translation.target_lang = "en", "zh"
        game = RuntimeSettings.capture(config).speech.whisper
        assert game.game_scene == "LoL"
        normal = replace(game, game_scene="general")
        wake = threading.Event()

        def start(cache, cfg):
            wake.clear()
            instance = SpeechRecognizer(replace(cfg, model_dir=str(cache)), model_ready_callback=wake.set)
            instance.model_updates.key = public
            scope.callback(instance.model_updates.close)
            instance.initialize()
            return instance

        def decode(r):
            result = r.transcribe_audio_bytes_with_language(pcm, 16000, incremental=True).text
            assert result
            return result

        def switch(r, scene):
            native = r._model
            count = len(requests)
            r.request_config(replace(r.config, game_scene=scene))
            r.prepare_pending_config()
            assert r.config.game_scene == scene and native is r._model
            assert len(requests) == count
            return decode(r)

        def settle(r):
            deadline = time.monotonic() + 30
            while r.model_updates.jobs and time.monotonic() < deadline:
                time.sleep(.02)
            assert not r.model_updates.jobs, r.model_updates.status

        cache = root / "lite/.models"
        old = cache / "modelscope/Systran/faster-whisper-base"
        old.mkdir(parents=True)
        for name in catalog.FILES["general"]:
            shutil.copyfile(args.stock / name, old / name)
        before = {f.name: file_hash(f) for f in old.iterdir()}
        r = start(cache, normal)
        assert not requests and r.model_updates.legacy
        expected = decode(r)
        moba = switch(r, "LoL")
        fps = switch(r, "fps")
        assert not r.model_updates.request("general", manual=True)
        assert not requests and before == {f.name: file_hash(f) for f in old.iterdir()}
        events.append(["legacy ModelScope, unchanged, no requests", expected, moba, fps])

        cache = root / "fresh/.models"
        fresh = start(cache, game)
        settle(fresh)
        assert fresh._managed.role == "general" and fresh._managed.version == "1.0.0"
        assert fresh._managed.identity == catalog.pinned_general().identity
        assert {src for src, path in requests if path.endswith("/general/model.bin")} == set(mirrors)
        assert not any(src == "index" for src, _ in requests)
        assert decode(fresh) == moba and switch(fresh, "fps") == fps
        assert switch(fresh, "general") == expected and switch(fresh, "fps") == fps
        events.append(["new INT8, mirror failover, same native model across scenes", fresh._managed.version])
        r = fresh
        first_path = r._managed.path
        publish("general", "1.1.0")
        blocked = True
        assert r.model_updates.request("general", manual=True)
        assert reached.wait(8), (requests, r.model_updates.status)
        assert decode(r) == fps
        release.set()
        blocked = False
        settle(r)
        assert wake.is_set() and r._managed.version == "1.0.0"
        r.prepare_pending_config()
        assert r._managed.version == "1.1.0" and decode(r) == fps
        events.append(["signed revision activated between calls", r._managed.version])
        native = r._transcribe_audio_array
        inputs = []

        def fail_once(audio, *args, **kw):
            inputs.append(audio.copy())
            if len(inputs) == 1:
                raise RuntimeError("injected decoder failure")
            return native(audio, *args, **kw)

        with patch.object(r, "_transcribe_audio_array", side_effect=fail_once):
            assert decode(r) == fps
        assert len(inputs) == 2 and np.array_equal(*inputs)
        assert r._managed.version == "1.0.0"
        events.append(["same audio replay after injected failure", r._managed.version])
        r.model_updates.close()
        r.cleanup()
        old_count = len(requests)
        offline = start(cache, replace(game, local_files_only=True))
        assert offline._managed.version == "1.0.0" and offline._managed.path == first_path
        assert decode(offline) == moba
        assert len(requests) == old_count
        events.append(["offline restart, pinned general restored", "0 requests"])
        count = len(requests)
        packaged = root / "cpu-full/_internal/.models"
        stage_general(args.general, packaged / "voxgo-asr/general/bundled")
        instance = start(packaged, replace(game, check_asr_updates=False))
        assert instance._managed.path.name == "bundled" and decode(instance) == moba
        assert len(requests) == count
        events.append(["bundled CPU Full INT8", "0 requests"])
        full = root / "full/_internal/.models"
        repo = full / "models--Systran--faster-whisper-base"
        (repo / "refs").mkdir(parents=True)
        revision = "a" * 40
        (repo / "refs/main").write_text(revision, encoding="ascii")
        shutil.copytree(old, repo / "snapshots" / revision)
        instance = start(full, normal)
        assert instance.model_updates.legacy and decode(instance) == expected
        assert len(requests) == count
        events.append(["existing Full snapshot layout reused", "0 requests"])
        assert all("/game" not in path for _, path in requests)
        print(json.dumps(dict(events=events, requests=requests, stock=before), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
