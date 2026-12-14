import os
import tempfile
from unittest.mock import patch

from django.http import Http404
from django.test import RequestFactory, TestCase

from website import views as website_views


class ServePwaTests(TestCase):
  def setUp(self):
    self.factory = RequestFactory()
    self._tmp_dir = tempfile.TemporaryDirectory()
    self.pwa_root = self._tmp_dir.name

    with open(os.path.join(self.pwa_root, 'index.html'), 'w', encoding='utf-8') as f:
      f.write('<html>ROOT_INDEX</html>')
    with open(os.path.join(self.pwa_root, 'index.txt'), 'w', encoding='utf-8') as f:
      f.write('ROOT_RSC')
    with open(os.path.join(self.pwa_root, 'sw.js'), 'w', encoding='utf-8') as f:
      f.write('// service worker')
    os.makedirs(os.path.join(self.pwa_root, '_next', 'static', 'chunks'), exist_ok=True)
    with open(
        os.path.join(self.pwa_root, '_next', 'static', 'chunks', 'app.js'),
        'w',
        encoding='utf-8',
    ) as f:
      f.write('console.log("app");')

    os.makedirs(os.path.join(self.pwa_root, 'species', 'detail'), exist_ok=True)
    with open(os.path.join(self.pwa_root, 'species', 'index.html'), 'w', encoding='utf-8') as f:
      f.write('<html>SPECIES_LIST</html>')
    with open(os.path.join(self.pwa_root, 'species', 'index.txt'), 'w', encoding='utf-8') as f:
      f.write('SPECIES_LIST_RSC')
    with open(os.path.join(self.pwa_root, 'species', 'detail', 'index.html'), 'w', encoding='utf-8') as f:
      f.write('<html>SPECIES_DETAIL</html>')
    with open(os.path.join(self.pwa_root, 'species', 'detail', 'index.txt'), 'w', encoding='utf-8') as f:
      f.write('SPECIES_DETAIL_RSC')

  def tearDown(self):
    self._tmp_dir.cleanup()

  def _read_body(self, response):
    try:
      return b''.join(response.streaming_content).decode('utf-8')
    finally:
      response.close()

  def test_directory_route_without_trailing_slash_serves_dir_index(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      resp = website_views.serve_pwa(self.factory.get('/species?type=bird'), path='species')
      self.assertEqual(resp.status_code, 200)
      self.assertIn('SPECIES_LIST', self._read_body(resp))

      resp_nested = website_views.serve_pwa(
          self.factory.get('/species/detail?id=1'), path='species/detail'
      )
      self.assertEqual(resp_nested.status_code, 200)
      self.assertIn('SPECIES_DETAIL', self._read_body(resp_nested))

  def test_directory_route_with_trailing_slash_serves_dir_index(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      resp = website_views.serve_pwa(self.factory.get('/species/?type=bird'), path='species/')
      self.assertEqual(resp.status_code, 200)
      self.assertIn('SPECIES_LIST', self._read_body(resp))

  def test_unknown_route_falls_back_to_root_index(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      resp = website_views.serve_pwa(self.factory.get('/unknown-route'), path='unknown-route')
      self.assertEqual(resp.status_code, 200)
      self.assertIn('ROOT_INDEX', self._read_body(resp))

  def test_api_prefix_raises_404(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      with self.assertRaises(Http404):
        website_views.serve_pwa(self.factory.get('/api/missing'), path='api/missing')
      with self.assertRaises(Http404):
        website_views.serve_pwa(self.factory.get('/api'), path='api')

  def test_missing_static_assets_raise_404_instead_of_index_html(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      for missing_asset in (
          '_next/static/chunks/stale-chunk.js',
          '_next/static/css/missing.css',
          'images/missing-bg.webp',
          'media/observation/image/missing.jpg',
          'static/missing-file',
          'icons/logo.svg',
          'favicon.ico',
          '_next/nonexistent-without-ext',
      ):
        with self.subTest(missing_asset=missing_asset):
          with self.assertRaises(Http404):
            website_views.serve_pwa(
                self.factory.get('/' + missing_asset), path=missing_asset
            )

  def test_cache_control_no_cache_on_index_and_sw_only(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      root_resp = website_views.serve_pwa(self.factory.get('/'), path='')
      self.assertEqual(root_resp['Cache-Control'], 'no-cache')
      self.assertIn('ROOT_INDEX', self._read_body(root_resp))

      route_resp = website_views.serve_pwa(self.factory.get('/species'), path='species')
      self.assertEqual(route_resp['Cache-Control'], 'no-cache')
      self.assertIn('SPECIES_LIST', self._read_body(route_resp))

      fallback_resp = website_views.serve_pwa(
          self.factory.get('/client-route'), path='client-route'
      )
      self.assertEqual(fallback_resp['Cache-Control'], 'no-cache')
      self.assertIn('ROOT_INDEX', self._read_body(fallback_resp))

      sw_resp = website_views.serve_pwa(self.factory.get('/sw.js'), path='sw.js')
      self.assertEqual(sw_resp['Cache-Control'], 'no-cache')
      self.assertIn('service worker', self._read_body(sw_resp))

      chunk_resp = website_views.serve_pwa(
          self.factory.get('/_next/static/chunks/app.js'),
          path='_next/static/chunks/app.js',
      )
      self.assertNotIn('Cache-Control', chunk_resp)
      self.assertIn('console.log', self._read_body(chunk_resp))

  def test_rsc_txt_payloads_no_cache_and_non_slash_fallback(self):
    with patch.object(website_views, 'PWA_ROOT', self.pwa_root):
      root_rsc = website_views.serve_pwa(self.factory.get('/index.txt'), path='index.txt')
      self.assertEqual(root_rsc.status_code, 200)
      self.assertEqual(root_rsc['Cache-Control'], 'no-cache')
      self.assertEqual(self._read_body(root_rsc), 'ROOT_RSC')

      dir_rsc = website_views.serve_pwa(
          self.factory.get('/species/index.txt'), path='species/index.txt'
      )
      self.assertEqual(dir_rsc.status_code, 200)
      self.assertEqual(dir_rsc['Cache-Control'], 'no-cache')
      self.assertEqual(self._read_body(dir_rsc), 'SPECIES_LIST_RSC')

      fallback_rsc = website_views.serve_pwa(
          self.factory.get('/species.txt'), path='species.txt'
      )
      self.assertEqual(fallback_rsc.status_code, 200)
      self.assertEqual(fallback_rsc['Cache-Control'], 'no-cache')
      self.assertEqual(self._read_body(fallback_rsc), 'SPECIES_LIST_RSC')

      nested_rsc = website_views.serve_pwa(
          self.factory.get('/species/detail.txt'), path='species/detail.txt'
      )
      self.assertEqual(nested_rsc.status_code, 200)
      self.assertEqual(nested_rsc['Cache-Control'], 'no-cache')
      self.assertEqual(self._read_body(nested_rsc), 'SPECIES_DETAIL_RSC')

      for missing_txt in ('nonexistent.txt', '.txt', 'species/..txt'):
        with self.subTest(missing_txt=missing_txt):
          with self.assertRaises(Http404):
            website_views.serve_pwa(self.factory.get('/' + missing_txt), path=missing_txt)

  def test_path_traversal_rejected_without_existence_oracle(self):
    with tempfile.TemporaryDirectory() as parent_dir:
      nested_pwa_root = os.path.join(parent_dir, 'pwa')
      os.makedirs(nested_pwa_root, exist_ok=True)
      with open(os.path.join(nested_pwa_root, 'index.html'), 'w', encoding='utf-8') as f:
        f.write('<html>ROOT_INDEX</html>')
      # Create a real sibling file outside PWA_ROOT
      with open(os.path.join(parent_dir, 'secret.txt'), 'w', encoding='utf-8') as f:
        f.write('TOP_SECRET')

      with patch.object(website_views, 'PWA_ROOT', nested_pwa_root):
        for bad_path in (
            '../secret.txt',
            '../nonexistent.txt',
            'species/../../secret.txt',
            '..\\secret.txt',
            '/etc/passwd',
        ):
          with self.subTest(bad_path=bad_path):
            with self.assertRaises(Http404):
              website_views.serve_pwa(self.factory.get('/' + bad_path), path=bad_path)
