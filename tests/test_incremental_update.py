"""Publisher, background stager and restart transaction use the same signed releases."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.revision_release import build, snapshot, verify_assets
from voxgo.diagnostics.reporter import DiagnosticsReporter
from voxgo.runtime.cuda_runtime import local_cuda_runtime_dir
from voxgo.runtime.dll_paths import _runtime_roots
from voxgo.translation.local_models import default_model_root
from voxgo.update import patch_install
from voxgo.update.installer import detect_edition
from voxgo.update.checker import UpdateCheckResult, UpdateSettings
from voxgo.update.runtime import UpdateRuntime
from voxgo.update.patch_client import installed, stage
from voxgo.update.patches import APP, METADATA, WORK, encoded, file_hash, verify_route
from voxgo.update.startup_window import StartupWindow, _LABELS, _progress


class StartupWindowTests(unittest.TestCase):
    def test_start_and_recovery_do_not_repeat_brand_or_invent_percentages(self):
        for phase in ("start", "restore"):
            self.assertTrue(all("VoxGo" not in text for text in _LABELS[phase]))
            first, second = (_progress(phase, 95, now) for now in (0.25, 0.75))
            self.assertEqual(first[0], "")
            self.assertNotEqual(first[1], second[1])
            for _, left, right in (first, second):
                self.assertTrue(0 <= left < right <= 100)

    def test_last_frame_is_painted_and_held_even_if_child_is_already_ready(self):
        with patch("voxgo.update.startup_window._language", return_value=0):
            window = StartupWindow(Path("."))
        gui, draw = Mock(), Mock()
        gui.IsWindow.side_effect = [True] * 60 + [False]
        window.report("done", 100)
        window.closed.set()
        with patch("voxgo.update.startup_window.time") as clock:
            clock.monotonic.side_effect = lambda: sum(c.args[0] for c in clock.sleep.call_args_list)
            window._animate(gui, 42, draw)
            self.assertGreaterEqual(clock.monotonic(), 0.5)
            self.assertLess(clock.monotonic(), 1)
        draw.assert_called_once_with("更新完成", "100%", 0, 100)
        gui.SetWindowText.assert_called_once_with(42, "VoxGo · 更新完成 · 100%")
        gui.UpdateWindow.assert_called_once_with(42)

    def test_progress_stays_below_completion_until_commit(self):
        self.assertEqual(_progress("verify", 48, 0), ("48%", 0, 48))
        self.assertEqual(_progress("trial", 92, 0), ("92%", 0, 92))
        self.assertEqual(_progress("trial", 100, 0), ("99%", 0, 99))


@unittest.skipUnless(os.name == 'nt', 'Windows file locking')
class RevisionTests(unittest.TestCase):
    def test_nested_app_and_legacy_preview_share_the_install_root(self):
        root = self.app.resolve()
        for executable in (root / APP, root / 'VoxGo.exe'):
            with self.subTest(executable=executable), patch('sys.frozen', True, create=True), \
                    patch('sys.executable', str(executable)), patch('sys._MEIPASS', str(root / '_internal'), create=True):
                self.assertEqual(DiagnosticsReporter(Path('unused')).runtime_dir(), root)
                self.assertEqual(default_model_root(), root / '.translation-models')
                self.assertEqual(local_cuda_runtime_dir(), root / 'runtime/cuda')
                self.assertEqual(_runtime_roots(), [root, root / '_internal'])
                self.assertEqual(detect_edition(), 'lite')

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = Path(temp.name) / '安装 包'
        self.target = Path(temp.name) / 'build'
        self.out = Path(temp.name) / 'assets'
        self.key = Ed25519PrivateKey.generate()
        (self.app / '_internal').mkdir(parents=True)
        (self.app / APP).write_bytes(b'old')
        (self.app / '_internal/gone').write_bytes(b'remove')
        (self.app / '_internal/package-info.json').write_bytes(b'{"package_type":"lite"}')
        self.base = snapshot(self.app, '0.6.2', 0, base64.b64encode(
            self.key.public_key().public_bytes_raw()).decode('ascii'))
        (self.app / METADATA).write_bytes(encoded(self.base))
        shutil.copytree(self.app, self.target)
        (self.app / 'user_settings.json').write_bytes(b'{"custom":1}')
        (self.app / '.models').mkdir()
        (self.app / '.models/keep.bin').write_bytes(b'user model')
        (self.target / APP).write_bytes(b'new')
        (self.target / '_internal/gone').unlink()
        (self.target / '_internal/added').write_bytes(b'new')
        self.first, self.rev1 = build(self.target, [self.base], 1, self.key, self.out)

    def stage(self, index):
        def local(url, checksum, destination, **kwargs):
            self.assertEqual(Path(url).name, checksum + '.zip')
            shutil.copyfile(self.out / (checksum + '.zip'), destination)
        return stage(self.app, index, local)

    def test_restart_rechecks_staged_patch_and_respects_disabled_setting(self):
        from voxgo.update import patch_restart

        result = self.stage(self.first)
        self.assertEqual(result.update.latest, '0.6.2 r1')
        self.assertEqual(self.stage(self.first).update.latest, result.update.latest)
        (self.app / 'VoxGo.exe').touch()
        with patch.object(patch_restart, '_patch_root', return_value=self.app), \
                patch.object(patch_restart, '_wait_and_restart') as restart:
            with self.assertRaises(RuntimeError):
                patch_restart.launch_patch_restart('0.7.1')
            settings = self.app / 'user_settings.json'
            settings.write_bytes(b'{"update":{"enabled":false}}')
            with self.assertRaises(RuntimeError):
                patch_restart.launch_patch_restart(result.update.latest)
            settings.write_bytes(b'{"update":{"enabled":true}}')
            payload = self.app / WORK / 'pending/payload.zip'
            data = payload.read_bytes()
            payload.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            with self.assertRaises(ValueError):
                patch_restart.launch_patch_restart(result.update.latest)
            restart.assert_not_called()
            self.assertEqual((self.app / APP).read_bytes(), b'old')

    def test_windows_restart_waits_for_previous_process_before_starting_launcher(self):
        from voxgo.update.patch_restart import _wait_and_restart

        # A stand-in launcher records the working directory without touching the
        # active VoxGo instance, its global Windows mutex or any user settings.
        shell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        launcher = self.app / 'VoxGo.exe'
        source = '''public class Program {
            public static void Main() {
                System.IO.File.WriteAllText("started.tmp", "ok");
                System.IO.File.Move("started.tmp", "relaunched");
            }
        }'''
        subprocess.run([str(shell), '-NoProfile', '-NonInteractive', '-Command',
                        "Add-Type -TypeDefinition $env:TEST_PROGRAM -OutputAssembly $env:TEST_EXE -OutputType WindowsApplication"],
                       env=dict(os.environ, TEST_PROGRAM=source, TEST_EXE=str(launcher)),
                       check=True, capture_output=True, timeout=30)
        marker = self.app / 'relaunched'
        with subprocess.Popen([sys.executable, '-c', 'import sys;sys.stdin.read()'], stdin=subprocess.PIPE) as client:
            helper = _wait_and_restart(launcher, client.pid)
            self.assertIsNone(helper.poll())
            self.assertFalse(marker.exists())
            client.communicate(timeout=10)
            self.assertEqual(helper.wait(timeout=10), 0)
        deadline = time.monotonic() + 5
        while not marker.is_file() and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertEqual(marker.read_text(), 'ok')
        # The marker can be visible before Windows releases the stand-in executable.
        while True:
            try:
                launcher.unlink()
                break
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.05)

    def test_direct_routes_and_protected_files(self):
        (self.target / APP).write_bytes(b'newer')
        second, _ = build(self.target, [self.base, self.rev1], 2, self.key, self.out)
        for source in (0, 1):
            with self.subTest(source=source):
                if source:
                    shutil.rmtree(self.app / WORK)
                    (self.app / APP).write_bytes(b'old')
                    (self.app / '_internal/gone').write_bytes(b'remove')
                    (self.app / '_internal/added').unlink()
                    self.stage(self.first)
                    patch_install.launch_updated(self.app, lambda rev: True)
                self.assertEqual(self.stage(second).status, 'patch_ready')
                self.assertTrue(patch_install.launch_updated(self.app, lambda rev: rev == 2))
                self.assertEqual(installed(self.app)['revision'], 2)
                self.assertEqual((self.app / APP).read_bytes(), b'newer')
                self.assertFalse((self.app / '_internal/gone').exists())
                self.assertEqual((self.app / '.models/keep.bin').read_bytes(), b'user model')
                self.assertEqual((self.app / 'user_settings.json').read_bytes(), b'{"custom":1}')

    def test_versioned_release_uses_signed_product_and_retains_full_fallback(self):
        from voxgo.update import patch_client
        from voxgo.update.checker import UpdateInfo

        self.stage(self.first)
        patch_install.launch_updated(self.app, lambda _: Mock())
        (self.target / APP).write_bytes(b'0.6.3')
        upgrade, rev2 = build(self.target, [self.base, self.rev1], 2, self.key, self.out, '0.6.3')

        def local(url, digest, destination, **kwargs):
            self.assertIn('/releases/download/v0.6.3/', url)
            shutil.copyfile(self.out / (digest + '.zip'), destination)

        settings = UpdateSettings()
        config = SimpleNamespace(update=settings)
        runtime = UpdateRuntime('0.6.2', lambda: config, lambda _: None, Mock(), Mock())
        available = UpdateCheckResult('available', update=UpdateInfo(latest='0.6.3'))
        overlay = Mock()
        with patch.object(patch_client, '_patch_root', return_value=self.app), \
                patch.object(patch_client, 'fetch_index', return_value=upgrade) as fetch, \
                patch.object(patch_client, 'stage', wraps=lambda *a, **kw: stage(*a, download=local, **kw)), \
                patch('voxgo.update.runtime.check_for_update', return_value=available):
            runtime._run(settings, True, overlay, lambda: False)
            self.assertEqual(overlay.handle_update_check_result.call_args.args[0].status, 'patch_ready')
            fetch.assert_called_with('0.6.2', 'lite', '0.6.3')
            patch_install.launch_updated(self.app, lambda _: Mock())
            self.assertEqual(installed(self.app)['files'], rev2['files'])
            self.assertEqual(patch_client.displayed_version('0.6.3'), '0.6.3')
            fetch.reset_mock()
            self.assertIsNone(patch_client.check_patch('0.6.3', settings, lambda: False))
            fetch.assert_not_called()
            fetch.return_value = None
            runtime._run(settings, True, overlay, lambda: False)
            self.assertIs(overlay.handle_update_check_result.call_args.args[0], available)

    def test_signed_legacy_and_new_routes_choose_their_own_repository(self):
        for version, product, repo in (
            ('0.7.0', '0.7.1', 'VoxGo_game_voice_trans'),
            ('0.7.2', '0.7.3', 'VoxGo-patches'),
            ('0.7.2', None, 'VoxGo-patches'),
        ):
            with self.subTest(version=version, product=product):
                app = self.app.parent / f'{version}-{product}'
                shutil.copytree(self.app, app)
                base = dict(self.base, base=version)
                (app / METADATA).write_bytes(encoded(base))
                index, _ = build(self.target, [base], 1, self.key, self.out, product)
                tag = f'v{product}' if product else f'patch-v{version}-r1'

                def fetch(url, digest, destination, **kwargs):
                    host = 'github.com' if version == '0.7.0' else 'gitcode.com'
                    self.assertEqual(url, f'https://{host}/zxbb1190/{repo}/releases/download/{tag}/{digest}.zip')
                    self.assertIs(kwargs['patch'], True)
                    shutil.copyfile(self.out / (digest + '.zip'), destination)

                with patch('voxgo.update.patch_client.download_package', side_effect=fetch) as download:
                    self.assertEqual(stage(app, index, product_version=product).status, 'patch_ready')
                    download.assert_called_once()
                patch_install.launch_updated(app, lambda _: Mock())
                self.assertEqual(installed(app)['revision'], 1)
                self.assertEqual((app / APP).read_bytes(), (self.target / APP).read_bytes())

    def test_mirror_retry_stages_only_a_verified_copy_and_cancellation_never_retries(self):
        from voxgo.update.installer import UpdateInstallError
        base = dict(self.base, base='0.7.2')
        index, _ = build(self.target, [base], 1, self.key, self.out, '0.7.3')
        for mode in ('timeout', 'corrupt', 'cancel', 'both_failed', 'not_found'):
            with self.subTest(mode=mode):
                app = self.app.parent / mode
                shutil.copytree(self.app, app)
                (app / METADATA).write_bytes(encoded(base))
                seen = []
                cancelled = threading.Event()

                def download(url, digest, destination, **kwargs):
                    self.assertFalse(destination.exists())
                    seen.append(url)
                    if len(seen) == 1:
                        destination.write_bytes(b'partial download')
                        if mode == 'cancel':
                            cancelled.set()
                        if mode == 'corrupt':
                            return
                        if mode == 'not_found':
                            raise UpdateInstallError('HTTP 404')
                        raise TimeoutError()
                    if mode == 'both_failed':
                        raise OSError('offline')
                    shutil.copyfile(self.out / (digest + '.zip'), destination)

                if mode == 'both_failed':
                    with self.assertRaises(OSError):
                        stage(app, index, download, cancelled.is_set, '0.7.3')
                else:
                    result = stage(app, index, download, cancelled.is_set, '0.7.3')
                    if mode == 'cancel':
                        self.assertIsNone(result)
                    else:
                        self.assertEqual(result.status, 'patch_ready')
                        self.assertEqual(result.update.latest, '0.7.3')
                self.assertTrue(seen[0].startswith('https://gitcode.com/zxbb1190/VoxGo-patches/'))
                if mode == 'cancel':
                    self.assertEqual(len(seen), 1)
                else:
                    self.assertEqual(seen, [seen[0], seen[0].replace('gitcode.com', 'github.com')])
                self.assertEqual((app / WORK / 'pending').exists(), mode not in ('cancel', 'both_failed'))
                self.assertEqual((app / APP).read_bytes(), b'old')

    def test_later_product_only_signs_routes_for_migrated_revisions(self):
        from scripts.product_release_routes import prepare_edition

        history = self.out / 'history'
        history.mkdir()
        sources = [dict(self.base, base='0.7.1'), dict(self.rev1, base='0.7.1', product_version='0.7.2')]
        for number, source in enumerate(sources):
            (history / f'lite-r{number}.inventory.json').write_bytes(encoded(source))
        (self.target / APP).write_bytes(b'next version')
        full_zip = self.out / 'full.zip'
        full_zip.write_bytes(bytes(8192))
        self.assertTrue(prepare_edition(self.target, full_zip, history, sources,
                                        self.key, self.out, '0.7.3', minimum=1))
        index = json.loads((self.out / 'indices/0.7.1/to-0.7.3/lite.json').read_bytes())
        self.assertEqual(set(json.loads(base64.b64decode(index['payload']))['routes']), {'1'})
        self.assertEqual(verify_route(index, sources[0], 1)[0], 2)

    def test_product_release_prepares_download_assets_and_hides_incompatible_routes(self):
        from scripts.product_release_routes import prepare_edition

        history = self.out / 'history'
        history.mkdir()
        for number, source in enumerate((self.base, self.rev1)):
            (history / f'lite-r{number}.inventory.json').write_bytes(encoded(source))
        (self.target / APP).write_bytes(b'new public version')
        full_zip = self.out / 'full.zip'
        full_zip.write_bytes(bytes(8192))
        self.assertTrue(prepare_edition(self.target, full_zip, history, [self.base, self.rev1],
                                        self.key, self.out, '0.6.3'))
        index = json.loads((self.out / 'indices/0.6.2/to-0.6.3/lite.json').read_bytes())
        self.assertTrue((self.out / 'assets' / (verify_route(index, self.base, 1)[1]['sha256'] + '.zip')).is_file())
        self.assertTrue((self.out / 'assets/patch-0.6.2-lite-r2.inventory.json').is_file())
        (self.target / '_internal/config.json').write_text('{}')
        self.assertFalse(prepare_edition(self.target, full_zip, history, [self.base, self.rev1],
                                         self.key, self.out, '0.6.4'))
        self.assertFalse((self.out / 'indices/0.6.2/to-0.6.4').exists())

    def test_manual_check_stages_on_worker_and_does_not_restart_app(self):
        from voxgo.update import patch_client
        config = SimpleNamespace(update=UpdateSettings())
        overlay = Mock()
        runtime = UpdateRuntime('0.6.2', lambda: config, lambda c: None, Mock(), Mock())
        def use_release_blob(root, index, cancelled, product_version=None):
            self.assertNotEqual(threading.current_thread(), threading.main_thread())
            return self.stage(index)
        with patch('sys.frozen', True, create=True), patch('sys.executable', str(self.app / APP)), \
                patch('voxgo.update.runtime.check_for_update', return_value=UpdateCheckResult('current')), \
                patch.object(patch_client, 'fetch_index', return_value=self.first) as fetch, \
                patch.object(patch_client, 'stage', side_effect=use_release_blob):
            self.assertTrue(runtime.request(True, overlay, lambda: False))
            runtime._thread.join(5)
            self.assertEqual(overlay.handle_update_check_result.call_args.args[0].status, 'patch_ready')
            self.assertEqual((self.app / APP).read_bytes(), b'old')
            config.update.enabled = False
            self.assertTrue(runtime.request(True, overlay, lambda: False))
            runtime._thread.join(5)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(overlay.handle_update_check_result.call_args.args[0].status, 'patch_available')

    def test_failed_start_is_restored_and_quarantined(self):
        self.stage(self.first)
        self.assertIsNone(patch_install.launch_updated(self.app, lambda rev: None))
        self.assertEqual((self.app / APP).read_bytes(), b'old')
        self.assertEqual((self.app / '_internal/gone').read_bytes(), b'remove')
        self.assertFalse((self.app / '_internal/added').exists())
        self.assertEqual(installed(self.app)['revision'], 0)
        self.assertEqual(self.stage(self.first).status, 'patch_repair')

    def test_crash_during_replacement_recovers_before_start(self):
        self.stage(self.first)
        real_replace = os.replace
        def crash(source, target):
            real_replace(source, target)
            if target == self.app / APP:
                raise SystemExit
        with patch.object(os, 'replace', side_effect=crash), self.assertRaises(SystemExit):
            patch_install.launch_updated(self.app, Mock())
        self.assertEqual((self.app / APP).read_bytes(), b'new')
        never = Mock(side_effect=AssertionError)
        patch_install.launch_updated(self.app, never)
        self.assertEqual((self.app / APP).read_bytes(), b'old')
        never.assert_not_called()

    def test_corrupt_payload_or_base_keeps_original(self):
        self.stage(self.first)
        (self.app / WORK / 'pending/payload.zip').write_bytes(b'tampered')
        patch_install.launch_updated(self.app, Mock(side_effect=AssertionError))
        self.assertEqual((self.app / APP).read_bytes(), b'old')
        (self.app / WORK / 'rejected').unlink()
        self.stage(self.first)
        (self.app / APP).write_bytes(b'local')
        patch_install.launch_updated(self.app, Mock(side_effect=AssertionError))
        self.assertEqual((self.app / APP).read_bytes(), b'local')

    def test_readback_and_deduplication_across_editions(self):
        history = self.out.parent / 'published-history'
        history.mkdir()
        for edition in ('lite', 'full', 'full-cuda'):
            for root in (self.app, self.target):
                (root / '_internal/package-info.json').write_bytes(encoded({'package_type': edition}))
            base = snapshot(self.app, '0.6.2', 0, self.base['public_key'])
            (history / f'{edition}-r0.inventory.json').write_bytes(encoded(base))
            build(self.target, [base], 1, self.key, self.out)
        blobs = list(self.out.glob('*.zip'))
        self.assertEqual(len(blobs), 1)
        verify_assets(self.out, history, '0.6.2', 1)
        blobs[0].write_bytes(b'bad upload')
        with self.assertRaises(ValueError):
            verify_assets(self.out, history, '0.6.2', 1)

    def test_running_handle_in_unicode_install_is_shared_until_last_process_exits(self):
        from voxgo.update.launcher import app_running, run_handle
        (self.app / 'running').touch()
        self.assertFalse(app_running(self.app))
        with run_handle(self.app), run_handle(self.app):
            self.assertTrue(app_running(self.app))
        self.assertFalse(app_running(self.app))

    def test_disk_full_before_swap_preserves_installation(self):
        self.stage(self.first)
        with patch('voxgo.update.patch_install.shutil.disk_usage', return_value=SimpleNamespace(free=1)):
            patch_install.launch_updated(self.app, Mock(side_effect=AssertionError))
        self.assertEqual((self.app / APP).read_bytes(), b'old')
        self.assertEqual(self.stage(self.first).status, 'patch_ready')

    def test_progress_only_reaches_complete_after_commit(self):
        self.stage(self.first)
        reports = []

        def progress(phase, value):
            reports.append((phase, value, installed(self.app)['revision']))

        self.assertTrue(patch_install.launch_updated(self.app, lambda _: True, progress))
        self.assertEqual(reports[-1], ('done', 100, 1))
        self.assertTrue(all(r == 0 for _, _, r in reports[:-1]))
        self.assertEqual([v for _, v, _ in reports], sorted(v for _, v, _ in reports))
        self.assertEqual({stage for stage, _, _ in reports}, {'verify', 'prepare', 'apply', 'trial', 'done'})

    def test_duplicate_activation_event_lasts_until_primary_exits(self):
        import uuid
        from voxgo.runtime import instance
        import win32event
        import _winapi
        with patch.object(instance, 'ACTIVATE', 'Local\\VoxGo.Test.' + uuid.uuid4().hex), \
                patch.object(instance, '_handle', None):
            self.assertTrue(instance.claim_desktop())
            primary = instance._handle
            try:
                with patch.object(instance, '_handle', None):
                    self.assertFalse(instance.claim_desktop())
                self.assertEqual(win32event.WaitForSingleObject(primary, 0), win32event.WAIT_OBJECT_0)
                self.assertEqual(win32event.WaitForSingleObject(primary, 0), win32event.WAIT_TIMEOUT)
            finally:
                _winapi.CloseHandle(primary)
            self.assertFalse(instance.signal(instance.ACTIVATE))

    def test_signature_identity_and_protected_paths(self):
        envelope = dict(self.first, signature=base64.b64encode(bytes(64)).decode())
        with self.assertRaises(InvalidSignature):
            self.stage(envelope)
        with self.assertRaises(ValueError):
            verify_route(self.first, dict(self.base, edition='full'), 0)
        body = json.loads(base64.b64decode(self.first['payload']))
        for name in ('_internal/../VoxGo.exe', 'VoxGo.exe', '_internal/.models/data', '_internal/config.json'):
            body['routes']['0']['changes'] = [[name, None, file_hash(self.app / APP)]]
            data = encoded(body)
            envelope = dict(payload=base64.b64encode(data).decode(),
                            signature=base64.b64encode(self.key.sign(data)).decode())
            with self.assertRaises((ValueError, RuntimeError)):
                self.stage(envelope)
        self.assertFalse((self.app / WORK / 'pending').exists())

