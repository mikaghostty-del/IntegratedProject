"""Public theme assets must bypass obsolete unversioned browser cache entries."""
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.templatetags.static import static
from django.test import SimpleTestCase, override_settings
from django.urls import reverse


class ThemeAssetsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []
        self.toggles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and attrs.get('rel') == 'stylesheet':
            self.assets.append(attrs['href'])
        elif tag == 'script' and 'src' in attrs:
            self.assets.append(attrs['src'])
        elif tag == 'button' and 'data-tema-toggle' in attrs:
            self.toggles.append(attrs)


class TemaCacheTests(SimpleTestCase):
    def assert_public_asset_contract(self):
        versions = []
        for url in ('/', reverse('cuentas:login')):
            with self.subTest(url=url, static_url=settings.STATIC_URL):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                parser = ThemeAssetsParser()
                parser.feed(response.content.decode())
                self.assertEqual(len(parser.toggles), 1)
                for asset in ('base.css', 'tema.css', 'tema.js'):
                    expected = static(f'agenda/{asset}')
                    matches = [urlsplit(src) for src in parser.assets
                               if urlsplit(src).path == urlsplit(expected).path]
                    self.assertEqual(len(matches), 1, asset)
                    self.assertTrue(matches[0].path.startswith(settings.STATIC_URL))
                    query = parse_qs(matches[0].query, keep_blank_values=True)
                    self.assertEqual(set(query), {'v'}, asset)
                    self.assertEqual(len(query['v']), 1)
                    self.assertTrue(query['v'][0], asset)
                    versions.append(query['v'][0])
        self.assertEqual(len(set(versions)), 1)

    def test_public_pages_share_versioned_theme_assets(self):
        self.assert_public_asset_contract()

    @override_settings(STATIC_URL='/assets/')
    def test_versioned_assets_preserve_custom_static_prefix(self):
        self.assert_public_asset_contract()
