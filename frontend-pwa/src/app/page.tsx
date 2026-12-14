'use client';

import Link from 'next/link';
import Image from 'next/image';
import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { folioContainer, folioItem, EASE_FOLIO } from '@/lib/motion';
import { useT } from '@/lib/i18n';

export default function LandingPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { t } = useT();

  useEffect(() => {
    if (authState.userToken) {
      router.replace('/home');
    }
  }, [authState.userToken, router]);

  if (authState.isLoading) {
    return (
      <div className="page-background flex items-center justify-center">
        <LoadingSpinner label={t('landing.openingJournal')} />
      </div>
    );
  }

  const naturalistYear = new Date().getFullYear() - 200;

  return (
    <div
      className="page-background min-h-screen flex flex-col p-3.5 sm:p-5"
      style={{
        paddingTop: 'max(env(safe-area-inset-top, 14px), 14px)',
        paddingBottom: 'max(env(safe-area-inset-bottom, 14px), 14px)',
      }}
    >
      {/* Full-page 18th-century book frontispiece border directly on rag paper */}
      <motion.main
        variants={folioContainer}
        initial="hidden"
        animate="visible"
        className="folio-page-border flex-1 max-w-md w-full mx-auto flex flex-col justify-between items-center text-center px-7 py-10 relative"
      >
        <span className="pointer-events-none absolute -top-[1px] -left-[1px] w-3.5 h-3.5 border-t border-l border-ink/50" aria-hidden="true" />
        <span className="pointer-events-none absolute -top-[1px] -right-[1px] w-3.5 h-3.5 border-t border-r border-ink/50" aria-hidden="true" />
        <span className="pointer-events-none absolute -bottom-[1px] -left-[1px] w-3.5 h-3.5 border-b border-l border-ink/50" aria-hidden="true" />
        <span className="pointer-events-none absolute -bottom-[1px] -right-[1px] w-3.5 h-3.5 border-b border-r border-ink/50" aria-hidden="true" />

        <motion.p
          variants={folioItem}
          className="font-old-standard text-[11px] uppercase tracking-[0.3em] text-ink-muted"
        >
          {t('landing.eyebrow', { year: naturalistYear })}
        </motion.p>

        <div className="w-full max-w-[290px] my-auto py-8">
          <motion.div
            variants={folioItem}
            className="relative w-24 h-28 mx-auto mb-5 flex items-center justify-center"
          >
            <Image
              src="/images/logo-leaf.png"
              alt={t('landing.logoAlt')}
              width={96}
              height={112}
              className="object-contain drop-shadow-[0_3px_8px_rgba(36,25,17,0.12)]"
              priority
            />
          </motion.div>

          <motion.h1
            variants={folioItem}
            className="text-[34px] font-old-standard tracking-[0.16em] text-ink leading-none mb-4 whitespace-nowrap"
          >
            NATURE GO
          </motion.h1>

          <motion.div variants={folioItem}>
            <RuleDivider className="my-4" width="sm" />
          </motion.div>

          <motion.p
            variants={folioItem}
            className="text-[19px] font-garamond italic text-ink-soft leading-relaxed mb-9"
          >
            {t('landing.tagline')}
          </motion.p>

          <motion.div
            variants={folioItem}
            transition={{ duration: 0.4, ease: EASE_FOLIO }}
            className="flex flex-col gap-3 w-full"
          >
            <Link href="/signin" className="btn-primary text-lg py-3 w-full">
              {t('landing.signIn')}
            </Link>
            <Link href="/signup" className="btn-secondary text-lg py-3 w-full">
              {t('landing.createAccount')}
            </Link>
          </motion.div>
        </div>

        <motion.p
          variants={folioItem}
          className="font-garamond italic text-xs tracking-[0.14em] text-ink-muted"
        >
          {t('landing.footer')}
        </motion.p>
      </motion.main>
    </div>
  );
}
