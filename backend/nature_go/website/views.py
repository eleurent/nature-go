import os
from django.http import Http404
from django.views.static import serve

PWA_ROOT = '/var/www/nature-go/pwa'


def serve_pwa(request, path=''):
  if path.startswith('api/') or path == 'api':
    raise Http404('API endpoint not found')

  pwa_root = PWA_ROOT

  if not path or path.endswith('/'):
    path = path.rstrip('/') + '/index.html' if path else 'index.html'

  full_path = os.path.join(pwa_root, path)

  if os.path.exists(full_path) and os.path.isfile(full_path):
    return serve(request, path, document_root=pwa_root)

  # Next.js static export with trailingSlash=true outputs <route>/index.html.
  dir_index = path.rstrip('/') + '/index.html'
  if os.path.isfile(os.path.join(pwa_root, dir_index)):
    return serve(request, dir_index, document_root=pwa_root)

  if '.' not in os.path.basename(path):
    html_path = path + '.html'
    if os.path.exists(os.path.join(pwa_root, html_path)):
      return serve(request, html_path, document_root=pwa_root)

  return serve(request, 'index.html', document_root=pwa_root)
