"""Exercise the release boundary without creating any GitHub releases."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from scripts import patch_distribution as transfer, product_release_routes as routes
from scripts import transition_release as transition
from voxgo.update.patch_sources import MAIN_REPO, PATCH_REPO
from voxgo.update.patches import file_hash


class PatchDistributionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assets = self.root / 'assets'
        self.assets.mkdir()
        self.checkout = self.root / 'publisher'
        self.checkout.mkdir()
        self.tag = 'v0.7.3'
        archive = self.root / 'test.zip'
        archive.write_bytes(b'example payload')
        self.archive = archive.rename(self.assets / (file_hash(archive) + '.zip'))
        self.inventory = self.assets / 'patch-0.7.2-lite-r1.inventory.json'
        self.inventory.write_bytes(b'{}')

    def test_only_public_patch_assets_are_transferred_without_text_conversion(self):
        with patch.object(transfer, 'CHUNK', 4):
            request = transfer.prepare_request(self.tag, self.assets, self.checkout)
        incoming = self.checkout / 'incoming'
        self.assertEqual(set(request), {self.inventory.name, self.archive.name})
        self.assertEqual(json.loads((incoming / 'request.json').read_bytes()),
                         {'tag': self.tag, 'assets': request})
        for name, metadata in request.items():
            chunks = [(incoming / f'{name}.{i}').read_bytes() for i in range(metadata['parts'])]
            self.assertEqual(b''.join(chunks), (self.assets / name).read_bytes())
            self.assertEqual(file_hash(self.assets / name), metadata['sha256'])

    def test_legacy_publications_and_unrelated_files_are_blocked(self):
        for tag in ('v0.7.1', 'patch-v0.7.1-r1', 'v0.7.0', 'main', 'v1/other'):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                transfer.prepare_request(tag, self.assets, self.checkout)
        (self.assets / 'user_settings.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            transfer.prepare_request(self.tag, self.assets, self.checkout)
        self.assertFalse((self.checkout / 'incoming').exists())

    def test_wrong_git_remote_rejected_before_sending_files(self):
        with patch.object(transfer.subprocess, 'check_output',
                          side_effect=[str(self.checkout), f'git@github.com:{MAIN_REPO}.git']) as git:
            with self.assertRaisesRegex(ValueError, 'Unexpected patch repository'):
                transfer.submit(self.tag, self.assets, self.checkout)
            self.assertEqual(git.call_count, 2)

    def test_existing_asset_must_match_before_publishing_indices(self):
        request = transfer.prepare_request(self.tag, self.assets, self.checkout)
        info = dict(tagName=self.tag, isDraft=False, assets=[dict(name=name) for name in request])

        def gh(command, **kwargs):
            self.assertEqual(command[command.index('--repo') + 1], PATCH_REPO)
            if command[2] == 'view':
                return transfer.subprocess.CompletedProcess(command, 0, stdout=json.dumps(info))
            self.assertEqual(command[2], 'download')
            destination = Path(command[-1])
            shutil.copytree(self.assets, destination, dirs_exist_ok=True)
            (destination / self.archive.name).write_bytes(b'corrupt')

        with patch.object(transfer, 'submit', return_value=request), patch.object(transfer.subprocess, 'run', gh):
            with self.assertRaisesRegex(ValueError, 'Published asset differs'):
                transfer.publish(self.tag, self.assets, self.checkout, self.root / 'downloaded')

    def test_history_uses_origin_of_each_release(self):
        def gh(command, check):
            Path(command[-1]).write_text('{}', encoding='utf8')

        for base, tags, expected in (
            ('0.7.0', ['v0.7.1'], [MAIN_REPO]),
            ('0.7.0', ['v0.7.1', 'v0.7.2'], [MAIN_REPO, PATCH_REPO]),
            ('0.7.2', ['patch-v0.7.2-r1', 'v0.7.3'], [PATCH_REPO, PATCH_REPO]),
        ):
            (self.root / 'lite-r0.inventory.json').write_bytes(b'{}')
            with patch.object(routes.subprocess, 'run', side_effect=gh) as download:
                routes.load_history(self.root, base, 'lite', tags)
                commands = [c.args[0] for c in download.call_args_list]
                self.assertEqual([c[c.index('--repo') + 1] for c in commands], expected)
                self.assertEqual(commands[-1][-3], f'patch-{base}-lite-r{len(tags)}.inventory.json')

    def test_transition_requires_nine_paths_and_only_073_also_supports_071(self):
        plan = Path(__file__).resolve().parents[1] / 'docs/releases/v0.7.2.patch-sources.json'
        configuration = json.loads(plan.read_text('utf8'))
        transition.validate_plan(configuration)
        for version, editions in configuration.items():
            for tags in editions.values():
                self.assertEqual(transition.first_revision('0.7.2', version, tags), 0)
                self.assertIsNone(transition.first_revision('0.7.3', version, tags))
                self.assertEqual(transition.first_revision('0.7.3', version, tags + ['v0.7.2']), len(tags))
                self.assertEqual(transition.first_revision('0.7.4', version, tags + ['v0.7.2']), len(tags) + 1)
        configuration['0.7.0']['lite'] = []
        with self.assertRaisesRegex(ValueError, 'nine'):
            transition.validate_plan(configuration)

    def test_073_all_fifteen_direct_upgrade_paths_are_required(self):
        plan = Path(__file__).resolve().parents[1] / 'docs/releases/v0.7.3.patch-sources.json'
        configuration = json.loads(plan.read_text('utf8'))
        transition.validate_plan(configuration, '0.7.3')
        paths = {(base, ed, r) for base, editions in configuration.items()
                 for ed, tags in editions.items()
                 for r in range(transition.first_revision('0.7.3', base, tags), len(tags) + 1)}
        self.assertEqual(len(paths), 15)
        for ed in ('lite', 'full', 'full-cuda'):
            self.assertEqual({(base, r) for base, edition, r in paths if ed == edition},
                             {('0.7.0', 1), ('0.7.0', 2), ('0.7.1', 0), ('0.7.1', 1), ('0.7.2', 0)})
        configuration['0.7.1']['full'].clear()
        with self.assertRaisesRegex(ValueError, 'fifteen'):
            transition.validate_plan(configuration, '0.7.3')

    def test_073_only_copies_legacy_payloads_to_main_release(self):
        extra = self.assets / ('b' * 64 + '.zip')
        extra.write_bytes(b'other')
        other = extra.rename(self.assets / (file_hash(extra) + '.zip'))
        legacy = {self.archive.name: self.archive.stat().st_size}
        all_zips = {**legacy, other.name: other.stat().st_size}
        with patch.object(transition, 'transition_payloads', side_effect=[all_zips, legacy]):
            self.assertEqual(transition.main_release_files(self.root, '0.7.3'), [self.archive.as_posix()])

    def test_073_full_can_only_retain_exact_stock_base(self):
        from scripts.revision_release import fixed_for_upgrade
        from voxgo.asr.model_catalog import pinned_general

        prefix = '_internal/.models/models--Systran--faster-whisper-base/'
        snapshot = prefix + 'snapshots/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/'
        config = '_internal/config.json'
        old = {
            config: '1' * 64,
            prefix + 'refs/main': 'a071211ff6001a1e7b512994cb14383d454762c634b7ea03651a2c7de41b5117',
            snapshot + 'config.json': '56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a',
            snapshot + 'model.bin': 'd01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9',
            snapshot + 'tokenizer.json': 'fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab',
            snapshot + 'vocabulary.txt': '34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913',
        }
        bundled = '_internal/.models/voxgo-asr/general/bundled/'
        new = {bundled + name: item['sha256'] for name, item in pinned_general().files.items()}
        new[config] = old[config]
        source = dict(base='0.7.2', fixed=old)
        target = dict(edition='full', fixed=new)
        self.assertEqual(fixed_for_upgrade(source, target, '0.7.3'), old)
        for name in (config, bundled + 'model.bin', '_internal/.models/extra', '_internal/runtime/cuda/a.dll'):
            modified = {**new, name: '0' * 64}
            self.assertEqual(fixed_for_upgrade(source, dict(target, fixed=modified), '0.7.3'), modified)
        damaged = {**old, snapshot + 'model.bin': '0' * 64}
        self.assertEqual(fixed_for_upgrade(dict(source, fixed=damaged), target, '0.7.3'), new)
        for edition in ('lite', 'full-cuda'):
            self.assertEqual(fixed_for_upgrade(source, dict(target, edition=edition), '0.7.3'), new)
        self.assertEqual(fixed_for_upgrade(source, target, None), new)
        self.assertEqual(fixed_for_upgrade(source, target, '0.7.4'), new)

    def test_main_release_list_contains_only_verified_payloads(self):
        expected = {self.archive.name: self.archive.stat().st_size}
        with patch.object(transition, 'transition_payloads', return_value=expected):
            self.assertEqual(transition.main_release_files(self.root), [self.archive.as_posix()])
            stray = self.assets / ('f' * 64 + '.zip')
            stray.write_bytes(b'unknown')
            with self.assertRaises(ValueError):
                transition.main_release_files(self.root)
            stray.unlink()
            self.archive.write_bytes(b'x' * expected[self.archive.name])
            with self.assertRaises(ValueError):
                transition.main_release_files(self.root)

    def test_legacy_clients_get_full_update_without_a_broken_route(self):
        plan = {'0.7.0': {'lite': ['v0.7.1']}, '0.7.1': {'full': []}}
        with patch.object(routes, 'APP_VERSION', '0.7.4'), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(Path, 'read_text', return_value=json.dumps(plan)), \
                patch.object(routes, 'restore') as restore, patch.object(routes, 'distribute') as send:
            output = self.root / 'out'
            routes.prepare('0.7.4', self.root, output)
            routes.publish('0.7.4', output)
            restore.assert_not_called()
            send.assert_not_called()
            self.assertFalse((output / 'indices').exists())

    def test_preflight_keeps_client_release_and_feeds_unchanged(self):
        path = Path(__file__).resolve().parents[1] / '.github/workflows/publish-release.yml'
        workflow = path.read_text(encoding='utf8')
        self.assertIn('default: true', workflow.split('preflight_only:', 1)[1].split('permissions:')[0])
        for name in ('Archive patch build inputs', 'Create GitHub Release',
                     'Sync GitCode Lite mirror', 'Update website release manifest'):
            self.assertIn(f"- name: {name}\n        if: github.event_name == 'push' || "
                          "github.event.inputs.preflight_only == 'false'\n", workflow)
        self.assertLess(workflow.index('Retain the exact preflight'), workflow.index('product_release_routes.py publish'))

    def test_both_workflows_use_the_patch_repository(self):
        folder = Path(__file__).resolve().parents[1] / '.github/workflows'
        release = (folder / 'publish-release.yml').read_text(encoding='utf8')
        patch_job = (folder / 'publish-patch.yml').read_text(encoding='utf8')
        for workflow in (release, patch_job):
            self.assertIn('repository: ' + PATCH_REPO, workflow)
            self.assertIn('secrets.VOXGO_PATCH_DEPLOY_KEY', workflow)
            self.assertNotIn('gh release create', workflow)
            self.assertNotIn('gh release upload', workflow)
        self.assertLess(release.index('product_release_routes.py publish'), release.index('Create GitHub Release'))
        self.assertLess(release.index('verify_transition.py'), release.index('product_release_routes.py publish'))
        self.assertLess(release.index('verify_073.py'), release.index('product_release_routes.py publish'))
        self.assertIn('steps.routes.outputs.transition_files', release)
        self.assertEqual(release.split('files: |')[1].split('fail_on_unmatched_files')[0].count('.zip'), 4)
        self.assertIn('patch_distribution.py --tag', patch_job)
        self.assertIn('gh release download $tag --repo $env:PATCH_REPO', patch_job)
