'use client';

import Link from 'next/link';
import RuleDivider from '@/components/ui/RuleDivider';
import { useT } from '@/lib/i18n';

export default function NotFound() {
  const { t } = useT();

  return (
    <div className="page-background min-h-screen flex flex-col items-center justify-center px-5 text-center">
      <div className="folio-double-frame rounded-sm max-w-sm w-full px-7 py-9">
        <p className="font-old-standard text-xs uppercase tracking-[0.24em] text-ink-muted mb-2">
          404
        </p>
        <h1 className="text-2xl font-old-standard text-ink mb-2">
          {t('notFound.title')}
        </h1>
        <RuleDivider className="my-4" width="sm" />
        <p className="font-garamond italic text-base text-ink-soft mb-6">
          {t('notFound.body')}
        </p>
        <Link href="/home" className="btn-primary text-base py-2.5 px-7">
          {t('common.returnHome')}
        </Link>
      </div>
    </div>
  );
}
