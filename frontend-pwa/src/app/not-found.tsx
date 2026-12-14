import Link from 'next/link';
import RuleDivider from '@/components/ui/RuleDivider';

export default function NotFound() {
  return (
    <div className="page-background min-h-screen flex flex-col items-center justify-center px-5 text-center">
      <div className="folio-double-frame rounded-sm max-w-sm w-full px-7 py-9">
        <p className="font-old-standard text-xs uppercase tracking-[0.24em] text-ink-muted mb-2">
          404
        </p>
        <h1 className="text-2xl font-old-standard text-ink mb-2">
          Page not found
        </h1>
        <RuleDivider className="my-4" width="sm" />
        <p className="font-garamond italic text-base text-ink-soft mb-6">
          This page could not be found in your journal.
        </p>
        <Link href="/home" className="btn-primary text-base py-2.5 px-7">
          Return home
        </Link>
      </div>
    </div>
  );
}
