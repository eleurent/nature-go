'use client';

import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowLeftIcon, CloseIcon } from './ArchivalIcons';
import { SPRING_TACTILE } from '@/lib/motion';
import { useT } from '@/lib/i18n';

interface TopBarProps {
  onBack?: () => void;
  backLabel?: string;
  backVariant?: 'arrow' | 'close';
  title?: string;
  rightSlot?: React.ReactNode;
  floating?: boolean;
  className?: string;
}

/**
 * Editorial book running header printed directly onto the rag paper.
 * Transparent at rest (no pale SaaS header band); gains a matching warm
 * parchment tint only once the reader scrolls content beneath it.
 */
export default function TopBar({
  onBack,
  backLabel,
  backVariant = 'arrow',
  title,
  rightSlot,
  floating = false,
  className = '',
}: TopBarProps) {
  const { t } = useT();
  const resolvedBackLabel = backLabel ?? t('common.back');
  const closeLabel = t('common.close');
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    if (floating) return;
    const onScroll = () => setScrolled(window.scrollY > 10);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, [floating]);

  if (floating) {
    return (
      <header
        className={`fixed top-0 left-0 right-0 z-30 pointer-events-none ${className}`}
        style={{ paddingTop: 'max(env(safe-area-inset-top, 12px), 12px)' }}
      >
        <div className="max-w-2xl mx-auto px-4 pb-2 flex items-center justify-between gap-2">
          <div className="min-w-[84px] flex items-center pointer-events-auto">
            {onBack && (
              <motion.button
                type="button"
                whileTap={{ scale: 0.95 }}
                transition={SPRING_TACTILE}
                onClick={onBack}
                aria-label={backVariant === 'close' ? closeLabel : resolvedBackLabel}
                className="btn-pill-nav"
              >
                {backVariant === 'close' ? (
                  <CloseIcon size={15} />
                ) : (
                  <>
                    <ArrowLeftIcon size={15} />
                    <span>{resolvedBackLabel}</span>
                  </>
                )}
              </motion.button>
            )}
          </div>
          <div className="min-w-[84px] flex items-center justify-end pointer-events-auto">
            {rightSlot}
          </div>
        </div>
      </header>
    );
  }

  return (
    <header
      className={`sticky top-0 z-30 transition-colors duration-200 ${
        scrolled ? 'backdrop-blur-sm' : ''
      } ${className}`}
      style={{
        paddingTop: 'max(env(safe-area-inset-top, 10px), 10px)',
        backgroundColor: scrolled ? 'rgba(239, 223, 185, 0.92)' : 'transparent',
      }}
    >
      <div className="max-w-2xl mx-auto px-4">
        <div className="h-11 flex items-center justify-between gap-2 border-b border-ink/[0.14]">
          <div className="min-w-[80px] flex items-center">
            {onBack && (
              <motion.button
                type="button"
                whileTap={{ scale: 0.94 }}
                transition={SPRING_TACTILE}
                onClick={onBack}
                aria-label={backVariant === 'close' ? closeLabel : resolvedBackLabel}
                className="inline-flex items-center gap-1.5 py-1 pr-2 -ml-1 font-garamond text-[17px] text-ink/85 hover:text-oxblood transition-colors"
              >
                {backVariant === 'close' ? (
                  <CloseIcon size={18} />
                ) : (
                  <>
                    <ArrowLeftIcon size={16} />
                    <span>{resolvedBackLabel}</span>
                  </>
                )}
              </motion.button>
            )}
          </div>

          {title && (
            <div className="flex-1 text-center min-w-0">
              <span className="font-old-standard text-[11.5px] tracking-[0.22em] uppercase text-ink/70 truncate block">
                {title}
              </span>
            </div>
          )}

          <div className="min-w-[80px] flex items-center justify-end">
            {rightSlot}
          </div>
        </div>
      </div>
    </header>
  );
}
