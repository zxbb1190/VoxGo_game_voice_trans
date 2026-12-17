"""Static-site localization, release synchronization and SEO contracts; offline."""
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts import build_localized_website as website
from scripts import build_website_changelog as changelog

ROOT = Path(__file__).resolve().parents[1]


class Tags(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def select(self, tag, **attrs):
        return [values for name, values in self.tags if name == tag and all(values.get(k) == v for k, v in attrs.items())]


class WebsiteLocalizationTests(unittest.TestCase):
    def make_root(self, folder):
        root = Path(folder)
        for rel in ('docs/index.html', 'docs/en/index.html', 'docs/sitemap.xml'):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text((ROOT / rel).read_text('utf-8'), encoding='utf-8')
        return root

    def test_committed_generated_pages_are_current_without_writing(self):
        self.assertEqual(website.build(root=ROOT, check=True), [])

    def test_guide_routes_and_chapters_are_local_for_each_language(self):
        urls = {lang: website.SITE + path + 'guide/' for lang, path in website.HOME_PATHS.items()}
        for lang, path in website.HOME_PATHS.items():
            with self.subTest(lang=lang):
                folder = ROOT / 'docs' / path.lstrip('/')
                home = Tags((folder / 'index.html').read_text('utf-8'))
                links = [a['href'] for a in home.select('a') if 'guide' in a.get('href', '')]
                base = path + 'guide/'
                self.assertGreaterEqual(links.count(base), 2)
                for part in ('#install', '#setup', '#api', '#model-picks', '#offline', '#no-subtitles', '#virtual-audio'):
                    self.assertIn(base + part, links)
                guide = Tags((folder / 'guide/index.html').read_text('utf-8'))
                self.assertEqual(guide.select('html')[0]['lang'], lang)
                self.assertEqual(guide.select('link', rel='canonical')[0]['href'], urls[lang])
                self.assertEqual({a['hreflang']: a['href'] for a in guide.select('link', rel='alternate')},
                                 {**urls, 'x-default': urls['zh-CN']})
                self.assertEqual({a['hreflang']: a['href'] for a in guide.select('a') if 'hreflang' in a},
                                 {code: base + 'guide/' for code, base in website.HOME_PATHS.items()})
                ids = [attrs['id'] for _, attrs in guide.tags if 'id' in attrs]
                self.assertEqual(len(ids), len(set(ids)))
                for link in links:
                    self.assertTrue(link.startswith(base), link)
                    if '#' in link:
                        self.assertIn(link.split('#')[1], ids)
                targets = {a['href'] for a in guide.select('a')}
                self.assertIn(path + '#download', targets)
                self.assertTrue(home.select('section', id='download'))
                self.assertFalse(any('github.com' in href for href in targets))
                for href in targets:
                    if href.startswith('#'):
                        self.assertIn(href[1:], ids)
                for chapter in ('install', 'setup', 'api', 'offline', 'audio', 'keys',
                                'phone', 'performance', 'updates', 'help'):
                    self.assertTrue(guide.select('section', id=chapter))
                    self.assertIn('#' + chapter, targets)
                for image in guide.select('img'):
                    src = image['src']
                    self.assertTrue(src.startswith((path + 'screens/', '/assets/')), src)
                    self.assertTrue((ROOT / 'docs' / src.lstrip('/')).is_file(), src)

    def test_api_guide_shows_current_public_defaults_without_accepting_keys(self):
        translation = json.loads((ROOT / 'config.example.json').read_text('utf-8'))['translation']
        for rel, source in website.build_guides().items():
            with self.subTest(page=rel):
                guide = Tags(source)
                self.assertFalse(guide.select('input') or guide.select('form') or guide.select('textarea'))
                self.assertTrue(guide.select('a', href='https://cloud.siliconflow.cn/i/iA6DF2nP'))
                defaults = source.split('<dl class="values">')[1].split('</dl>')[0]
                self.assertEqual(re.findall(r'<code [^>]*>(.*?)</code>', defaults),
                                 [translation['model'], translation['endpoint']])
                self.assertTrue(guide.select('details', id='api-errors'))

    def test_guide_model_examples_and_official_channels(self):
        providers = [
            ('https://platform.openai.com/api-keys',
             'https://api.openai.com/v1/chat/completions'),
            ('https://platform.deepseek.com/api_keys',
             'https://api.deepseek.com/chat/completions'),
            ('https://bailian.console.aliyun.com/cn-beijing/settings/api-key',
             'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'),
            ('https://bigmodel.cn/usercenter/proj-mgmt/apikeys',
             'https://open.bigmodel.cn/api/paas/v4/chat/completions'),
            ('https://docs.ollama.com/api/openai-compatibility',
             'http://127.0.0.1:11434/v1/chat/completions'),
        ]
        for rel, source in website.build_guides().items():
            with self.subTest(page=rel):
                guide = Tags(source)
                self.assertTrue(guide.select('a', href='#providers'))
                self.assertTrue(guide.select('a', href='https://cloud.siliconflow.cn/models'))
                catalog = source.split('id="model-picks"')[1].split('id="providers"')[0]
                examples = re.findall(r'<code data-copy="[^"]+">([^<]+)</code>', catalog)
                for model in ('tencent/Hunyuan-MT-7B', 'Qwen/Qwen3-8B', 'deepseek-ai/DeepSeek-V4.1-Flash',
                              'Qwen/Qwen3-30B-A3B-Instruct-2507'):
                    self.assertIn(model, examples)
                for url, endpoint in providers:
                    self.assertTrue(guide.select('a', href=url))
                    row = source.split(url)[1].split('</dd>')[0]
                    self.assertEqual(re.findall(r'<code data-copy="[^"]+">([^<]+)</code>', row), [endpoint])

    def test_guide_virtual_audio_route_and_monitoring(self):
        for rel, source in website.build_guides().items():
            with self.subTest(page=rel):
                guide = Tags(source)
                self.assertTrue(guide.select('a', href='https://vb-audio.com/Cable/'))
                self.assertTrue(guide.select('a', href='#virtual-audio'))
                route = source.split('class="cable-route"')[1].split('<ol')[0]
                self.assertEqual(re.findall(r'<strong>(.*?)</strong>', route), ['CABLE Input', 'CABLE Output'])
                self.assertIn('mmsys.cpl', source)

    def test_five_pages_have_self_canonical_and_identical_reciprocal_hreflang(self):
        expected = {**{code: website.SITE + path for code, path in website.HOME_PATHS.items()}, 'x-default': website.SITE + '/'}
        descriptions, titles = set(), set()
        for locale, path in website.HOME_PATHS.items():
            source = (ROOT / 'docs' / path.lstrip('/') / 'index.html').read_text('utf-8')
            tags = Tags(source)
            self.assertEqual(tags.select('html')[0]['lang'], locale)
            self.assertEqual(tags.select('link', rel='canonical'), [{'rel': 'canonical', 'href': website.SITE + path}])
            self.assertEqual({item['hreflang']: item['href'] for item in tags.select('link', rel='alternate')}, expected)
            self.assertEqual(tags.select('meta', property='og:url')[0]['content'], website.SITE + path)
            description = tags.select('meta', name='description')[0]['content']
            self.assertEqual(description, tags.select('meta', property='og:description')[0]['content'])
            self.assertEqual(description, tags.select('meta', name='twitter:description')[0]['content'])
            self.assertIn('Beta', description)
            self.assertLessEqual(len(tags.select('meta', name='keywords')[0]['content'].split(',')), 12)
            self.assertEqual(len(tags.select('meta', property='og:locale:alternate')), 4)
            descriptions.add(description)
            titles.add(tags.select('meta', property='og:title')[0]['content'])
            current = tags.select('a', **{'aria-current': 'page'})
            self.assertEqual(len(current), 1)
            self.assertEqual(current[0]['href'], path)
            self.assertEqual({item['hreflang'] for item in tags.select('a') if 'hreflang' in item}, set(website.HOME_PATHS))
        self.assertEqual(len(descriptions), 5)
        self.assertEqual(len(titles), 5)

    def test_generation_is_idempotent_and_preserves_published_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            website.build(root)
            self.assertEqual(website.build(root, check=True), [])
            english = Tags((root / 'docs/en/index.html').read_text('utf-8'))
            urls = [a['href'] for a in english.select('a') if '/releases/' in a.get('href', '')]
            for locale in website.GENERATED:
                tags = Tags((root / f'docs/{locale}/index.html').read_text('utf-8'))
                self.assertEqual([a['href'] for a in tags.select('a') if '/releases/' in a.get('href', '')], urls)

    def test_mirror_version_does_not_advance_with_github_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            path = root / 'docs/en/index.html'
            source = re.sub(
                r'(github\.com/zxbb1190/VoxGo_game_voice_trans/releases/download/)v\d+\.\d+\.\d+/VoxGo-v\d+\.\d+\.\d+',
                r'\g<1>v0.6.1/VoxGo-v0.6.1', path.read_text('utf-8'))
            source = re.sub(
                r'(gitcode\.com/zxbb1190/VoxGo/releases/download/)v\d+\.\d+\.\d+/VoxGo-v\d+\.\d+\.\d+',
                r'\g<1>v0.5.2/VoxGo-v0.5.2', source)
            source = re.sub(r'(China mirror \(Lite v)\d+\.\d+\.\d+', r'\g<1>0.5.2', source)
            path.write_text(source, encoding='utf-8')
            website.build(root)
            messages = website.load_messages()
            for locale in website.GENERATED:
                localized = (root / f'docs/{locale}/index.html').read_text('utf-8')
                self.assertIn('github.com/zxbb1190/VoxGo_game_voice_trans/releases/download/v0.6.1/', localized)
                self.assertIn('gitcode.com/zxbb1190/VoxGo/releases/download/v0.5.2/', localized)
                self.assertIn(website.translate('China mirror (Lite v0.5.2)', locale, messages), localized)
                self.assertNotIn('gitcode.com/zxbb1190/VoxGo/releases/download/v0.6.1/', localized)

    def test_dynamic_version_and_release_date_are_not_hardcoded(self):
        messages = website.load_messages()
        for locale in website.GENERATED:
            self.assertIn('v0.6.1', website.translate('China mirror (Lite v0.6.1)', locale, messages))
            self.assertIn('2026-11-01', website.translate('2026-11-01 / LATEST RELEASE', locale, messages))
            text = website.translate('Public downloads remain v0.6.0 until v0.6.1 is released.', locale, messages)
            self.assertIn('v0.6.0', text)
            self.assertIn('v0.6.1', text)

    def test_missing_translation_fails_before_any_page_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            english = root / 'docs/en/index.html'
            english.write_text(english.read_text('utf-8').replace('Start with Lite.', 'A brand new untranslated sentence.'), encoding='utf-8')
            before = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            with self.assertRaisesRegex(ValueError, 'Missing ja website translation'):
                website.build(root)
            self.assertEqual(before, {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_catalog_rejects_missing_locale_and_lost_version_fields(self):
        for data in ([['Version v0.6.0', 'バージョンv0.6.0', '버전 v0.6.0']],
                     [['Version v0.6.0', 'バージョン', '버전 v0.6.0', 'Версия v0.6.0']]):
            with self.subTest(data=data), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'messages.json'
                path.write_text(json.dumps(data), encoding='utf-8')
                with self.assertRaises(ValueError):
                    website.load_messages(path)

    def test_illustrative_subtitle_pairs_and_localized_image_alts_are_preserved(self):
        alts = set()
        for locale, path in website.HOME_PATHS.items():
            page = ROOT / 'docs' / path.lstrip('/') / 'index.html'
            source = page.read_text('utf-8')
            tags = Tags(source)
            target = locale if locale in website.GENERATED else 'zh-CN'
            self.assertEqual(len(tags.select('strong', lang=target)), 3)
            self.assertIn('We need to reach the tower before dark.', source)
            self.assertEqual('天黑前，我们得赶到那座塔。' in source, target == 'zh-CN')
            if locale in website.GENERATED:
                online = website.translate('Online', locale, website.load_messages())
                self.assertIn(f'<span class="demo-mode">{online}</span>', source)
            self.assertNotIn('alt="VoxGo Logo"', source)
            self.assertNotIn("Your game shouldn't stop at a language barrier.", source)
            self.assertIn('397760e037f20a1dcf00fef3c18818bb', source)
            self.assertIn('/assets/js/home.js', source)
            self.assertEqual(len(tags.select('audio', src='/assets/home/scene.mp3')), 1)
            images = [img for img in tags.select('img') if img.get('src', '').startswith('screens/')]
            self.assertEqual(len(images), 3)
            for image in images:
                self.assertTrue(image['alt'])
                self.assertTrue((page.parent / image['src']).is_file())
                alts.add(image['alt'])
        self.assertEqual(len(alts), 15)

    def test_homepages_are_indexable_and_share_cards_match_static_content(self):
        for locale, path in website.HOME_PATHS.items():
            source = (ROOT / 'docs' / path.lstrip('/') / 'index.html').read_text('utf-8')
            tags = Tags(source)
            metadata = website.load_metadata()[locale]
            self.assertEqual(len(tags.select('h1')), 1)
            self.assertEqual(len(tags.select('title')), 1)
            for item in tags.select('meta'):
                if item.get('name', '').lower() in {'robots', 'googlebot', 'bingbot', 'baiduspider'}:
                    self.assertNotRegex(item['content'].lower(), r'\b(?:none|noindex|nofollow|nosnippet)\b')
            self.assertEqual(len(tags.select('meta', name='robots')), 1)
            self.assertEqual(len(tags.select('meta', name='description')), 1)
            self.assertEqual(len(tags.select('link', rel='alternate')), 6)
            self.assertEqual(tags.select('meta', name='keywords')[0]['content'], metadata['keywords'])
            self.assertEqual(tags.select('meta', property='og:title')[0]['content'], metadata['title'])
            self.assertEqual(tags.select('meta', name='twitter:title')[0]['content'], metadata['title'])
            self.assertEqual(tags.select('meta', name='twitter:card')[0]['content'], 'summary_large_image')
            image = f'/assets/home/share-{locale}.jpg'
            self.assertTrue((ROOT / 'docs' / image.lstrip('/')).is_file())
            self.assertEqual(tags.select('meta', property='og:image')[0]['content'], website.SITE + image)
            self.assertEqual(tags.select('meta', name='twitter:image')[0]['content'], website.SITE + image)
            structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.S)[1])
            self.assertEqual(structured['url'], website.SITE + path)
            self.assertEqual(structured['description'], metadata['description'])
            self.assertEqual(structured['image'], website.SITE + image)
            ids = [attrs['id'] for _, attrs in tags.tags if 'id' in attrs]
            self.assertEqual(len(ids), len(set(ids)))
            for fragment in ('story', 'app-audio', 'languages', 'modes', 'cinema', 'patch-notes',
                             'download', 'steps', 'community', 'faq', 'safety'):
                self.assertIn(fragment, ids)
            self.assertEqual(source.count(changelog.HOME_START), 1)
            self.assertEqual(source.count(changelog.HOME_END), 1)

    def test_sitemap_and_changelog_generator_keep_all_five_homepages(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            releases = [{'tag_name': 'v0.5.2', 'published_at': '2026-10-06T00:00:00Z'}]
            with patch.object(changelog, 'DOCS', docs):
                changelog.write_sitemap(releases)
            sitemap = (docs / 'sitemap.xml').read_text('utf-8')
            self.assertEqual(website.sitemap_with_languages(sitemap), sitemap)
            ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
            urls = {e.text for e in ET.fromstring(sitemap).findall('s:url/s:loc', ns)}
            self.assertTrue({website.SITE + path for path in website.HOME_PATHS.values()} <= urls)
            self.assertTrue({website.SITE + path + 'guide/' for path in website.HOME_PATHS.values()} <= urls)
            self.assertNotIn('https://voxgo.cn/changelog/v0.6.0/', urls)
            self.assertIn('<lastmod>2026-10-06</lastmod>', sitemap)

    def test_future_release_workflow_generates_and_stages_localized_pages(self):
        workflow = (ROOT / '.github/workflows/publish-release.yml').read_text('utf-8')
        self.assertLess(workflow.index('python scripts/build_localized_website.py --write'),
                        workflow.index('git add $manifestPath'))
        self.assertIn('python scripts/build_localized_website.py --check', workflow)
        for locale in website.GENERATED:
            self.assertIn(f'docs/{locale}/index.html', workflow)


if __name__ == '__main__':
    unittest.main()
