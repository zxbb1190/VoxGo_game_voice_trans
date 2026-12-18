"""Exercise both release jobs and the real client downloader without publishing anything."""
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import publish_gitcode_patches as mirror
from voxgo.update import installer, patch_client
from voxgo.update.patch_sources import patch_urls


class PatchMirrorTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tag = 'patch-v0.7.2-r1'
        self.data = b'official patch'
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.path = self.root / (self.digest + '.zip')
        self.path.write_bytes(self.data)
        self.primary, self.backup = patch_urls(self.tag, self.digest)
        self.cdn = f'https://file-cdn.gitcode.com/1234/releases/untagger_1/{self.path.name}?signed=1'

    def test_redirects_are_bound_to_the_requested_origin_and_digest(self):
        for url in (self.primary, self.backup):
            installer._validate_download_url(url, patch_digest=self.digest)
            with self.assertRaises(installer.UpdateInstallError):
                installer._validate_download_url(url)
        for url in (self.primary.replace('VoxGo-patches', 'VoxGo'), self.primary + '?url=x',
                    self.primary.replace(self.tag, 'v0.7.1'), self.primary.replace('https:', 'http:'),
                    self.primary.replace(self.digest, '0' * 64)):
            with self.assertRaises(installer.UpdateInstallError):
                installer._validate_download_url(url, patch_digest=self.digest)
        for origin, destination in ((self.primary, self.cdn.replace(self.digest, '0' * 64)),
                                    (self.primary, self.cdn.replace('gitcode.com', 'gitcode.com.invalid')),
                                    (self.primary, 'https://release-assets.githubusercontent.com/file'),
                                    (self.backup, self.cdn), (self.primary, self.backup)):
            with self.assertRaises(installer.UpdateInstallError):
                installer._validate_download_url(destination, True, patch_digest=self.digest, patch_origin=origin)

    def test_public_readback_uses_pinned_client_and_rejects_corruption(self):
        def response(data):
            stream = io.BytesIO(data)
            stream.headers = {'Content-Length': str(len(data))}
            stream.geturl = lambda: self.cdn
            return stream

        with patch.object(installer.network, 'build_opener') as opener, patch.object(mirror.time, 'sleep'):
            request = opener.return_value.open
            request.side_effect = lambda *a, **kw: response(self.data)
            mirror._verify_download(self.primary, self.path)
            self.assertEqual(request.call_args.kwargs['timeout'], 8)
            request.side_effect = lambda *a, **kw: response(self.data[::-1])
            with self.assertRaises(mirror.PublishError):
                mirror._verify_download(self.primary, self.path)

    def test_slow_or_damaged_gitcode_stream_uses_github_without_parallel_downloads(self):
        route = {'sha256': self.digest, 'size': len(self.data)}
        for failure in ('stall', 'checksum', 'redirect', 'disk'):
            with self.subTest(failure=failure), patch.object(installer.network, 'build_opener') as opener, \
                    patch.object(installer, 'time') as clock, patch.object(installer.shutil, 'disk_usage') as usage:
                usage.return_value.free = 0 if failure == 'disk' else 10**9
                clock.monotonic.side_effect = [0, 16, 17, 18]
                gitcode = io.BytesIO(self.data[:2] if failure == 'stall' else self.data[::-1])
                gitcode.headers = {'Content-Length': str(len(self.data))}
                gitcode.geturl = lambda: 'https://other.example/patch.zip' if failure == 'redirect' else self.cdn
                github = io.BytesIO(self.data)
                github.headers = {}
                github.geturl = lambda: 'https://release-assets.githubusercontent.com/download'
                request = opener.return_value.open
                request.side_effect = [gitcode, github]
                out = self.root / (failure + '.zip')
                if failure == 'disk':
                    with self.assertRaises(installer.UpdateStorageError):
                        patch_client._download_patch(self.tag, route, out, lambda: False, None)
                    request.assert_called_once()
                    self.assertFalse(out.exists())
                else:
                    self.assertTrue(patch_client._download_patch(self.tag, route, out, lambda: False, None))
                    self.assertEqual([c.args[0].full_url for c in request.call_args_list], [self.primary, self.backup])
                    self.assertEqual(out.read_bytes(), self.data)

    def test_setup_checks_owner_and_bootstraps_only_a_patch_project(self):
        missing = mirror.PublishError('GitCode GET returned HTTP 404')
        project = {'full_name': 'zxbb1190/VoxGo-patches', 'private': False}
        with patch.object(mirror, '_api_json', side_effect=[missing, {'login': 'other'}]) as api:
            with self.assertRaises(mirror.PublishError):
                mirror.ensure_repository('secret')
            self.assertEqual(api.call_count, 2)
        with patch.object(mirror, '_api_json', side_effect=[missing, {'login': 'zxbb1190'}, project]) as api:
            mirror.ensure_repository('secret')
            self.assertEqual(api.call_args.args[0], '/user/repos')
            self.assertEqual(api.call_args.kwargs['payload']['path'], 'VoxGo-patches')
            self.assertTrue(api.call_args.kwargs['payload']['auto_init'])
        with patch.object(mirror, '_api_json', return_value=project) as api:
            mirror.ensure_repository('secret')
            api.assert_called_once()

    def test_release_retries_verify_existing_attachments_without_replacing_them(self):
        (self.root / 'lite.json').write_text('{}')
        (self.root / 'lite-r1.inventory.json').write_text('{}')
        release = {'tag_name': self.tag, 'assets': [{'name': self.path.name, 'browser_download_url': self.primary}]}
        with patch.object(mirror, 'ensure_repository'), patch.object(mirror, '_api_json', return_value=release) as api, \
                patch.object(mirror, '_verify_download') as verify:
            mirror.publish(self.tag, self.root, 'token')
            api.assert_called_once_with('/tags/' + self.tag, 'token', api=mirror.RELEASE_API)
            self.assertIn('VoxGo-patches/releases', mirror.RELEASE_API)
            verify.assert_called_once_with(self.primary, self.path)

    def test_product_and_revision_releases_direct_users_to_the_full_app(self):
        for tag in ('v0.7.3', self.tag):
            with self.subTest(tag=tag), patch.object(mirror, 'ensure_repository'), \
                    patch.object(mirror, '_public_head', return_value='a' * 40), \
                    patch.object(mirror, 'ensure_attachment'), patch.object(mirror, '_verify_download'), \
                    patch.object(mirror, '_api_json', side_effect=[
                        mirror.PublishError('HTTP 404'), {'tag_name': tag, 'assets': []}
                    ]) as api:
                mirror.publish(tag, self.root, 'token')
                create = api.call_args.kwargs
                self.assertEqual(create['method'], 'POST')
                self.assertEqual(create['payload']['tag_name'], tag)
                body = create['payload']['body']
                self.assertIn('https://voxgo.cn/#download', body)
                self.assertIn('https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/latest', body)
                self.assertIn('请勿手动下载或解压', body)
                self.assertIn('设置 → 关于 → 检查更新', body)
                self.assertIn('Settings → About → Check for updates', body)

    def test_new_product_upload_and_readback(self):
        tag = 'v0.7.3'
        release = {'tag_name': tag, 'assets': []}
        uploaded = dict(release, assets=[{'name': self.path.name, 'browser_download_url': 'https://gitcode.com/verified'}])
        api = Mock(side_effect=[mirror.PublishError('HTTP 404'), release, {'url': 'https://example.com/upload', 'headers': {}}, uploaded])
        with patch.object(mirror, 'ensure_repository'), patch.object(mirror, '_api_json', api), \
                patch.object(mirror, '_public_head', return_value='a' * 40), \
                patch('scripts.publish_gitcode_release._request') as request, patch.object(mirror, '_verify_download') as verify:
            request.return_value.__enter__.return_value.status = 201
            mirror.publish(tag, self.root, 'token')
            self.assertEqual(request.call_args.kwargs['method'], 'PUT')
            self.assertEqual(request.call_args.kwargs['data'], self.data)
            self.assertTrue(all(call.kwargs['api'] == mirror.RELEASE_API for call in api.call_args_list))
            verify.assert_called_once_with(patch_urls(tag, self.digest)[0], self.path)

    def test_invalid_or_legacy_input_never_touches_mirror(self):
        with patch.object(mirror, 'ensure_repository') as ensure:
            with self.assertRaises(mirror.PublishError):
                mirror.publish('v0.7.1', self.root, 'token')
            self.path.write_bytes(b'bad')
            with self.assertRaises(mirror.PublishError):
                mirror.publish(self.tag, self.root, 'token')
            ensure.assert_not_called()

    def test_mirror_steps_only_follow_verified_github_assets_and_precede_indices(self):
        workflows = Path(__file__).resolve().parents[1] / '.github/workflows'
        for kind, verification, website in (
                ('release', 'product_release_routes.py publish', 'Create GitHub Release'),
                ('patch', 'revision_release.py verify', 'Advance the website indices')):
            text = (workflows / f'publish-{kind}.yml').read_text(encoding='utf8')
            position = text.index('scripts/publish_gitcode_patches.py')
            self.assertLess(text.index(verification), position)
            self.assertLess(position, text.index(website))
            self.assertIn('secrets.GITCODE_TOKEN', text[:position])
