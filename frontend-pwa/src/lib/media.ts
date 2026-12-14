import { API_URL } from './api';

/**
 * Resolves a media URL returned by the Django backend into a browser-fetchable URL.
 * Handles relative `/media/` paths as well as hard-coded localhost/127.0.0.1 origins.
 */
export function resolveMediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;

  const base = API_URL.endsWith('/') ? API_URL : `${API_URL}/`;

  const devPrefixes = [
    'http://localhost:8000/',
    'http://127.0.0.1:8000/',
    'http://localhost/',
    'http://127.0.0.1/',
  ];
  for (const prefix of devPrefixes) {
    if (trimmed.startsWith(prefix)) {
      return base + trimmed.slice(prefix.length);
    }
  }

  if (trimmed.startsWith('/media/')) {
    return base + trimmed.slice(1);
  }
  if (trimmed.startsWith('media/')) {
    return base + trimmed;
  }

  return trimmed;
}
