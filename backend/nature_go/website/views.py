import os
from django.core.exceptions import SuspiciousFileOperation
from django.http import Http404
from django.utils._os import safe_join
from django.views.static import serve

PWA_ROOT = '/var/www/nature-go/pwa'
STATIC_ASSET_ROOTS = frozenset({'_next', 'images', 'media', 'static'})
NO_CACHE_BASENAMES = frozenset({'index.html', 'index.txt', 'sw.js'})


def _safe_resolve(pwa_root, rel_path):
  if '\x00' in rel_path or '..' in rel_path.replace('\\', '/').split('/'):
    raise Http404('Invalid path')
  try:
    return safe_join(pwa_root, rel_path)
  except (SuspiciousFileOperation, ValueError):
    raise Http404('Invalid path')


def _is_static_asset_path(rel_path):
  cleaned = rel_path.strip('/')
  if not cleaned:
    return False
  if '.' in os.path.basename(cleaned):
    return True
  first_segment = cleaned.split('/', 1)[0]
  return first_segment in STATIC_ASSET_ROOTS


def _serve_file(request, rel_path, pwa_root):
  response = serve(request, rel_path, document_root=pwa_root)
  if os.path.basename(rel_path) in NO_CACHE_BASENAMES:
    response['Cache-Control'] = 'no-cache'
  return response


def serve_pwa(request, path=''):
  if path.startswith('api/') or path == 'api':
    raise Http404('API endpoint not found')

  pwa_root = PWA_ROOT
  _safe_resolve(pwa_root, path)

  if not path or path.endswith('/'):
    candidate_path = path.rstrip('/') + '/index.html' if path else 'index.html'
  else:
    candidate_path = path

  full_path = _safe_resolve(pwa_root, candidate_path)
  if os.path.isfile(full_path):
    return _serve_file(request, candidate_path, pwa_root)

  # Next.js static export with trailingSlash=true outputs <route>/index.txt for RSC payloads.
  # Resolve <route>.txt -> <route>/index.txt so non-trailing-slash history entries don't 404
  # into a full MPA reload.
  if candidate_path.endswith('.txt') and os.path.basename(candidate_path) != 'index.txt':
    route_prefix = candidate_path[:-4].rstrip('/')
    if route_prefix and '.' not in route_prefix.split('/'):
      dir_rsc = route_prefix + '/index.txt'
      if os.path.isfile(_safe_resolve(pwa_root, dir_rsc)):
        return _serve_file(request, dir_rsc, pwa_root)

  # Next.js static export with trailingSlash=true outputs <route>/index.html.
  dir_index = candidate_path.rstrip('/') + '/index.html'
  if os.path.isfile(_safe_resolve(pwa_root, dir_index)):
    return _serve_file(request, dir_index, pwa_root)

  if '.' not in os.path.basename(candidate_path):
    html_path = candidate_path + '.html'
    if os.path.isfile(_safe_resolve(pwa_root, html_path)):
      return _serve_file(request, html_path, pwa_root)

  if _is_static_asset_path(path):
    raise Http404('Static asset not found')

  return _serve_file(request, 'index.html', pwa_root)
