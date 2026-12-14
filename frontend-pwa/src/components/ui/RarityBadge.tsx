'use client';

import React from 'react';
import { getRarityTheme } from '@/lib/rarity';
import { useT } from '@/lib/i18n';

interface RarityBadgeProps {
  rarity?: string | null;
  size?: 'sm' | 'md';
  className?: string;
}

export default function RarityBadge({
  rarity,
  size = 'md',
  className = '',
}: RarityBadgeProps) {
  const { language } = useT();
  if (!rarity) return null;
  const theme = getRarityTheme(rarity, language);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-[3px] border font-garamond italic tracking-wide ${theme.bg} ${theme.border} ${theme.text} ${
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-3 py-0.5 text-[15px]'
      } ${className}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${theme.dot}`} aria-hidden="true" />
      <span>{theme.label}</span>
    </span>
  );
}
