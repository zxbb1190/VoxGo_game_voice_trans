"""Publication gates and local site synchronization; all inputs are fixtures."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_localized_website as website
from scripts import build_website_changelog as changelog
from scripts import release_metadata as metadata

ROOT = Path(__file__).resolve().parents[1]


class ReleaseMetadataTests(unittest.TestCase):
    def test_current_release_can_render_in_all_website_languages(self):
        from voxgo.app_info import APP_VERSION
        with tempfile.TemporaryDirectory() as folder:
            packages = Path(folder)
            for edition in metadata.EDITIONS:
                (packages / metadata.package_name(APP_VERSION, edition)).write_bytes(b'fixture')
            body, _ = metadata.render_notes(ROOT, APP_VERSION, packages)
            release = dict(tag_name='v' + APP_VERSION, body=body, published_at='2026-12-01T00:00:00Z')
            block = changelog.home_block([release], 'en')
            messages = website.load_messages()
            for locale in website.GENERATED:
                with self.subTest(locale=locale):
                    parser = website.LocalizedPage(locale, messages)
                    parser.feed(block)
                    parser.close()
                    self.assertIn(APP_VERSION, ''.join(parser.parts))

    def fixture(self, folder):
        root = Path(folder)
        (root / 'docs').mkdir()
        (root / 'docs/update.json').write_text(json.dumps({'latest': '0.5.2'}), encoding='utf-8')
        for relative in ('docs/index.html', 'docs/en/index.html',
                         'docs/sitemap.xml', 'docs/releases/v0.6.0.md', 'README.md', 'README_EN.md'):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / relative).read_bytes())
            if relative in ('docs/index.html', 'docs/en/index.html'):
                page = path.read_text('utf-8')
                page = re.sub(r'(gitcode\.com/zxbb1190/VoxGo/releases/download/)v\d+\.\d+\.\d+/VoxGo-v\d+\.\d+\.\d+', r'\g<1>v0.5.2/VoxGo-v0.5.2', page)
                page = re.sub(r'(China mirror \(Lite v)\d+\.\d+\.\d+', r'\g<1>0.5.2', page)
                page = re.sub(r'(国内镜像下载（Lite v)\d+\.\d+\.\d+', r'\g<1>0.5.2', page)
                path.write_text(page, encoding='utf-8')
        packages = root / 'release'
        packages.mkdir()
        for edition in metadata.EDITIONS:
            (packages / metadata.package_name('0.6.0', edition)).write_bytes(edition.encode())
        notes, hashes = metadata.render_notes(root, '0.6.0', packages)
        release = {'tag_name': 'v0.6.0', 'published_at': '2026-10-30T04:00:00Z',
                   'draft': False, 'prerelease': False, 'body': notes, 'assets': []}
        for edition in metadata.EDITIONS:
            name = metadata.package_name('0.6.0', edition)
            release['assets'].append({'name': name, 'state': 'uploaded', 'size': len(edition),
                                     'digest': 'sha256:' + hashes[edition],
                                     'browser_download_url': metadata.REPO + '/releases/download/v0.6.0/' + name})
        return root, notes, hashes, release

    def test_notes_keep_bilingual_features_beta_limits_and_all_artifact_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, notes, hashes, release = self.fixture(folder)
            zh, en = changelog.release_notes(notes)
            self.assertGreaterEqual(len(zh), 10)
            self.assertEqual(len(zh), len(en))
            self.assertIn('### Known limitations (Beta)', notes)
            self.assertIn('统一跟随原有隐私开关', notes)
            self.assertNotIn('Unreleased', notes)
            self.assertNotIn('git push', notes)
            for edition, digest in hashes.items():
                self.assertIn(metadata.package_name('0.6.0', edition), notes)
                self.assertIn(digest, notes)

    def test_download_list_excludes_automatic_patch_payloads(self):
        with tempfile.TemporaryDirectory() as folder:
            _, _, _, release = self.fixture(folder)
            release["html_url"] = metadata.REPO + "/releases/tag/v0.6.0"
            payload = "ab" * 32 + ".zip"
            release["assets"].append({"name": payload, "size": 123,
                                      "browser_download_url": release["html_url"] + "/" + payload})
            page = changelog.version_page(release)
            self.assertNotIn(payload, page)
            for edition in metadata.EDITIONS:
                self.assertIn(metadata.package_name("0.6.0", edition), page)

    def test_future_main_release_blocks_extra_attachments_before_site_sync(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _, hashes, release = self.fixture(folder)
            release['tag_name'] = 'v0.7.4'
            for asset in release['assets']:
                for field in ('name', 'browser_download_url'):
                    asset[field] = asset[field].replace('0.6.0', '0.7.4')
            manifest = root / 'docs/update.json'
            before = manifest.read_bytes()
            for name in ('a' * 64 + '.zip', 'patch-0.7.1-lite-r1.inventory.json'):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'exactly the four'):
                    metadata.sync_site(root, '0.7.4', dict(release, assets=release['assets'] + [{'name': name}]), hashes)
                self.assertEqual(manifest.read_bytes(), before)

    def test_transition_only_syncs_with_exact_verified_main_payloads(self):
        name = 'a' * 64 + '.zip'
        with tempfile.TemporaryDirectory() as folder, patch.object(metadata, 'transition_payloads', return_value={name: 5}):
            root, _, hashes, release = self.fixture(folder)
            release['tag_name'] = 'v0.7.2'
            for asset in release['assets']:
                for field in ('name', 'browser_download_url'):
                    asset[field] = asset[field].replace('0.6.0', '0.7.2')
            (root / 'docs/releases/v0.7.2.md').write_bytes((ROOT / 'docs/releases/v0.7.2.md').read_bytes())
            manifest = root / 'docs/update.json'
            before = manifest.read_bytes()
            payload = dict(name=name, size=5, digest='sha256:' + name[:-4], state='uploaded',
                           browser_download_url=f'{metadata.REPO}/releases/download/v0.7.2/{name}')
            for extras in ([], [payload, payload], [dict(payload, size=6)], [dict(payload, digest=None)],
                           [dict(payload, browser_download_url='https://example.com')],
                           [payload, dict(name='patch-0.7.1-lite-r1.inventory.json')]):
                with self.assertRaises(ValueError):
                    metadata.sync_site(root, '0.7.2', dict(release, assets=release['assets'] + extras), hashes)
                self.assertEqual(manifest.read_bytes(), before)
            release['assets'].append(payload)
            metadata.sync_site(root, '0.7.2', release, hashes)
            self.assertEqual(json.loads(manifest.read_bytes())['latest'], '0.7.2')

    def test_upgrade_steps_only_appear_in_detailed_notes(self):
        body = ("### 更新内容\n- 修复已知问题。\n### What's new\n- Fixed known issues.\n"
                "### Lite 升级 / Updating Lite\n\nBack up <settings>.\n\n### Downloads\n- archive.zip")
        release = dict(tag_name='v0.6.1', body=body, published_at='2026-11-18', html_url='https://example.com')
        self.assertEqual(changelog.release_notes(body), (['修复已知问题。'], ['Fixed known issues.']))
        self.assertNotIn('Back up', changelog.home_block([release], 'en'))
        page = changelog.version_page(release)
        self.assertIn('<p>Back up &lt;settings&gt;.</p>', page)
        self.assertNotIn('archive.zip', page)

    def test_reject_missing_wrong_or_unpublished_assets_before_writing(self):
        for scenario in ('missing', 'digest', 'url', 'draft', 'tag'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as folder:
                root, _, hashes, release = self.fixture(folder)
                before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
                if scenario == 'missing': release['assets'].pop()
                if scenario == 'digest': release['assets'][0]['digest'] = 'sha256:' + '0' * 64
                if scenario == 'url': release['assets'][0]['browser_download_url'] = 'https://example.com/wrong.zip'
                if scenario == 'draft': release['draft'] = True
                if scenario == 'tag': release['tag_name'] = 'v0.5.2'
                with self.assertRaises(ValueError): metadata.sync_site(root, '0.6.0', release, hashes)
                self.assertEqual(before, {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_published_site_keeps_old_mirror_until_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _, hashes, release = self.fixture(folder)
            manifest = root / 'docs/update.json'
            previous = json.loads(manifest.read_text('utf8'))
            previous['gitcode_lite'] = {'version': '0.5.2', 'url': 'old-mirror'}
            manifest.write_text(json.dumps(previous), encoding='utf8')
            metadata.sync_site(root, '0.6.0', release, hashes)
            result = json.loads((root / 'docs/update.json').read_text('utf-8'))
            self.assertNotIn('gitcode_lite', result)
            self.assertEqual(result['latest'], '0.6.0')
            self.assertEqual(result['sha256_full'], hashes['full'])
            self.assertIn('Beta', '\n'.join(result['notes_en']))
            for relative in ('docs/index.html', 'docs/en/index.html'):
                page = (root / relative).read_text('utf-8')
                self.assertNotIn('<p class="release-status">', page)
                self.assertNotIn('<p class="release-draft">', page)
                self.assertIn('gitcode.com/zxbb1190/VoxGo/releases/download/v0.5.2/', page)
                self.assertIn(metadata.REPO + '/releases/download/v0.6.0/', page)
            for relative in ('README.md', 'README_EN.md'):
                readme = (root / relative).read_text('utf-8')
                self.assertIn('hub.xerj.org/contributors/zxbb1190', readme)
                self.assertNotIn('v0.6.0 candidate', readme)
                self.assertNotIn('v0.6.0 候选', readme)

    def test_short_notes_appear_in_update_manifest_and_leave_release_text_intact(self):
        with tempfile.TemporaryDirectory() as folder:
            root, original, hashes, release = self.fixture(folder)
            short = {'zh': ['修复了已知问题。'], 'en': ['Fixed known issues.']}
            path = root / 'docs/releases/v0.6.0.update-notes.json'
            path.write_text(json.dumps(short), encoding='utf8')
            metadata.sync_site(root, '0.6.0', release, hashes)
            manifest = json.loads((root / 'docs/update.json').read_text('utf8'))
            self.assertEqual(manifest['notes_zh'], short['zh'])
            self.assertEqual(manifest['notes_en'], short['en'])
            self.assertEqual(manifest['notes'], short['en'])
            self.assertEqual(release['body'], original)
            self.assertIn('Beta', '\n'.join(changelog.release_notes(release['body'])[1]))

    def test_verified_mirror_and_real_notes_generate_all_three_locales(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _, hashes, release = self.fixture(folder)
            metadata.sync_site(root, '0.6.0', release, hashes, mirror_verified=True)
            from voxgo.update.checker import parse_update_manifest
            published = parse_update_manifest(json.loads((root / 'docs/update.json').read_text('utf8')))
            self.assertEqual(published.verified_gitcode_lite_url(),
                             'https://gitcode.com/zxbb1190/VoxGo/releases/download/v0.6.0/VoxGo-v0.6.0-lite.zip')
            for locale, relative in (('zh', 'docs/index.html'), ('en', 'docs/en/index.html')):
                path = root / relative
                page = path.read_text('utf-8')
                start = page.index(changelog.HOME_START) + len(changelog.HOME_START)
                end = page.index(changelog.HOME_END)
                path.write_text(page[:start] + '\n' + changelog.home_block([release], locale) + '\n' + page[end:], 'utf-8')
            website.build(root=root)
            self.assertEqual(website.build(root=root, check=True), [])
            for relative in website.HOME_PATHS.values():
                page = (root / 'docs' / relative.strip('/') / 'index.html').read_text('utf-8')
                self.assertIn(f'id="hero-version">VOXGO {published.latest}</span>', page)
            for locale in website.GENERATED:
                page = (root / f'docs/{locale}/index.html').read_text('utf-8')
                self.assertIn('gitcode.com/zxbb1190/VoxGo/releases/download/v0.6.0/', page)
                self.assertNotIn('class="release-draft"', page)
                self.assertIn('/changelog/v0.6.0/', page)

    def test_mirror_retry_does_not_downgrade_or_advertise_unconfirmed_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _, hashes, release = self.fixture(folder)
            release['assets'][0].pop('digest')
            metadata.sync_site(root, '0.6.0', release, hashes, mirror_verified=True)
            path = root / 'docs/update.json'
            data = json.loads(path.read_text('utf8'))
            self.assertNotIn('gitcode_lite', data)
            data['latest'] = '0.6.1'
            path.write_text(json.dumps(data), encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'newer published'):
                metadata.sync_site(root, '0.6.0', release, hashes, mirror_verified=True)
            self.assertEqual(json.loads(path.read_text('utf8')), data)


if __name__ == '__main__':
    unittest.main()
