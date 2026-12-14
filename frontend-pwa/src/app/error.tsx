'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import RuleDivider from '@/components/ui/RuleDivider';
import { useT } from '@/lib/i18n';

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const { t } = useT();

  useEffect(() => {
    console.error('Unhandled page error:', error);
  }, [error]);

  return (
    <div className="page-background min-h-screen flex flex-col items-center justify-center px-5 text-center">
      <div className="folio-double-frame rounded-sm max-w-sm w-full px-7 py-9">
        <h1 className="text-2xl font-old-standard text-ink mb-2">
          {t('error.title')}
        </h1>
        <RuleDivider className="my-4" width="sm" />
        <p className="font-garamond italic text-base text-ink-soft mb-6">
          {t('error.body')}
        </p>
        <div className="flex flex-col gap-3">
          <button onClick={reset} className="btn-primary text-base py-2.5 w-full">
            {t('common.tryAgain')}
          </button>
          <Link href="/home" className="btn-secondary text-base py-2.5 w-full">
            {t('common.returnHome')}
          </Link>
        </div>
        {(error?.message || error?.digest) && (
          <details className="mt-5 pt-4 border-t border-ink/15 text-left">
            <summary className="cursor-pointer select-none font-garamond text-sm text-ink-muted hover:text-ink transition-colors">
              {t('error.details')}
            </summary>
            <pre className="mt-2 p-2.5 rounded bg-ink/[0.04] border border-ink/10 font-mono text-[11px] leading-relaxed text-ink-soft whitespace-pre-wrap break-words max-h-40 overflow-auto">
              {error.message || 'Unknown error'}
              {error.digest ? `\nDigest: ${error.digest}` : ''}
            </pre>
          </details>
        )}
      </div>
    </div>
  );
}
