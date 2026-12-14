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

    os.makedirs(os.path.join(self.pwa_root, 'species', 'detail'), exist_ok=True)
    with open(os.path.join(self.pwa_root, 'species', 'index.html'), 'w', encoding='utf-8') as f:
      f.write('<html>SPECIES_LIST</html>')
    with open(os.path.join(self.pwa_root, 'species', 'detail', 'index.html'), 'w', encoding='utf-8') as f:
      f.write('<html>SPECIES_DETAIL</html>')

  def tearDown(self):
    self._tmp_dir.cleanup()

  def _read_body(self, response):
    return b''.join(response.streaming_content).decode('utf-8')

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
