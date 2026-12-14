'use client';

import { useEffect } from 'react';
import './globals.css';

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error('Unhandled application error:', error);
  }, [error]);

  return (
    <html lang="en">
      <body
        className="page-background min-h-screen flex flex-col items-center justify-center px-5 text-center"
        style={{ backgroundColor: '#f4ebd0', color: '#241911' }}
      >
        <div
          className="folio-double-frame rounded-sm max-w-sm w-full px-7 py-9"
          style={{
            backgroundColor: '#faf3e0',
            border: '1px solid rgba(36, 25, 17, 0.25)',
          }}
        >
          <h1 className="text-2xl font-serif mb-2">Something went wrong</h1>
          <p className="italic text-base opacity-80 mb-6">
            An unexpected error occurred while loading this page.
          </p>
          <div className="flex flex-col gap-3">
            <button
              type="button"
              onClick={reset}
              className="btn-primary text-base py-2.5 w-full"
            >
              Try again
            </button>
            <a href="/home/" className="btn-secondary text-base py-2.5 w-full">
              Return home
            </a>
          </div>
          {(error?.message || error?.digest) && (
            <details className="mt-5 pt-4 border-t border-ink/15 text-left">
              <summary className="cursor-pointer select-none text-sm opacity-75 hover:opacity-100 transition-opacity">
                Error details
              </summary>
              <pre className="mt-2 p-2.5 rounded bg-ink/[0.04] border border-ink/10 font-mono text-[11px] leading-relaxed whitespace-pre-wrap break-words max-h-40 overflow-auto">
                {error.message || 'Unknown error'}
                {error.digest ? `\nDigest: ${error.digest}` : ''}
              </pre>
            </details>
          )}
        </div>
      </body>
    </html>
  );
}
