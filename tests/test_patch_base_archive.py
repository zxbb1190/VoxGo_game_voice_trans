import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.patch_base_archive import INPUTS


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch_base_archive.py"


class PatchBaseArchiveTests(unittest.TestCase):
    def test_remote_roundtrip_retry_and_conflicting_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            remote, checkout, build = (root / name for name in ("origin.git", "checkout", "build"))
            subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
            subprocess.run(["git", "init", str(checkout)], check=True, capture_output=True)
            subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=checkout, check=True)
            build.mkdir()
            expected = {name: (name + "\r\nline two\n").encode("ascii") for name in INPUTS}
            for name, content in expected.items():
                (build / name).write_bytes(content)

            def run(action, target, check=True):
                return subprocess.run([sys.executable, str(SCRIPT), action, "--version", "0.6.2",
                                       "--directory", str(target)], cwd=checkout, check=check,
                                      capture_output=True)

            run("store", build)
            run("store", build)
            (build / "patch-python.txt").write_bytes(b"different toolchain")
            self.assertNotEqual(run("store", build, check=False).returncode, 0)
            restored = root / "restored"
            run("restore", restored)
            self.assertEqual({p.name: p.read_bytes() for p in restored.iterdir()}, expected)
