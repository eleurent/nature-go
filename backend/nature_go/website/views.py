import os
from django.core.exceptions import SuspiciousFileOperation
from django.http import Http404
from django.utils._os import safe_join
from django.views.static import serve

PWA_ROOT = '/var/www/nature-go/pwa'


def _safe_resolve(pwa_root, rel_path):
  if '\x00' in rel_path or '..' in rel_path.replace('\\', '/').split('/'):
    raise Http404('Invalid path')
  try:
    return safe_join(pwa_root, rel_path)
  except (SuspiciousFileOperation, ValueError):
    raise Http404('Invalid path')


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
    return serve(request, candidate_path, document_root=pwa_root)

  # Next.js static export with trailingSlash=true outputs <route>/index.html.
  dir_index = candidate_path.rstrip('/') + '/index.html'
  if os.path.isfile(_safe_resolve(pwa_root, dir_index)):
    return serve(request, dir_index, document_root=pwa_root)

  if '.' not in os.path.basename(candidate_path):
    html_path = candidate_path + '.html'
    if os.path.isfile(_safe_resolve(pwa_root, html_path)):
      return serve(request, html_path, document_root=pwa_root)

  return serve(request, 'index.html', document_root=pwa_root)
