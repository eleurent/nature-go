'use client';

import React from 'react';
import { motion } from 'framer-motion';
import { EASE_FOLIO } from '@/lib/motion';

interface RuleDividerProps {
  className?: string;
  ornament?: 'diamond' | 'none';
  width?: 'sm' | 'md' | 'full';
  animate?: boolean;
}

/**
 * Crisp 18th-century printer's tapering rule divider with optional ink-draw reveal.
 */
export default function RuleDivider({
  className = '',
  ornament = 'diamond',
  width = 'md',
  animate = true,
}: RuleDividerProps) {
  const widthClass =
    width === 'sm' ? 'max-w-[140px]' : width === 'md' ? 'max-w-[240px]' : 'w-full';

  return (
    <motion.div
      initial={animate ? { opacity: 0, scaleX: 0.65 } : false}
      animate={{ opacity: 1, scaleX: 1 }}
      transition={{ duration: 0.5, ease: EASE_FOLIO }}
      className={`flex items-center justify-center gap-2.5 mx-auto w-full ${widthClass} ${className}`}
      aria-hidden="true"
    >
      <svg viewBox="0 0 100 4" preserveAspectRatio="none" className="h-[2.5px] flex-1 text-ink/55">
        <path d="M0 2 Q50 0.6 100 2 Q50 3.4 0 2 Z" fill="currentColor" />
      </svg>
      {ornament === 'diamond' && (
        <svg viewBox="0 0 10 10" className="w-[7px] h-[7px] text-ink/50 flex-shrink-0">
          <path d="M5 0.5 L9.5 5 L5 9.5 L0.5 5 Z" fill="currentColor" />
        </svg>
      )}
      <svg viewBox="0 0 100 4" preserveAspectRatio="none" className="h-[2.5px] flex-1 text-ink/55">
        <path d="M0 2 Q50 0.6 100 2 Q50 3.4 0 2 Z" fill="currentColor" />
      </svg>
    </motion.div>
  );
}
