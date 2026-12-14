'use client';

import { useCallback } from 'react';
import { useSettings } from '@/contexts/SettingsContext';
import {
  formatArchivalDate as formatArchivalDateCore,
  formatDate as formatDateCore,
  formatRelativeTime as formatRelativeTimeCore,
  Language,
  translate,
  TranslationKey,
} from '@/lib/i18nCore';

export * from '@/lib/i18nCore';
export { getRarityLabel, getRarityTheme } from '@/lib/rarity';
export { getTitle, TITLES, TITLES_FR } from '@/lib/titles';

export function useT() {
  const { language, setLanguage } = useSettings();

  const t = useCallback(
    (key: TranslationKey, params?: Record<string, string | number>) =>
      translate(language, key, params),
    [language]
  );

  const formatDate = useCallback(
    (dateInput: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
      formatDateCore(dateInput, language, options),
    [language]
  );

  const formatArchivalDate = useCallback(
    (dateInput: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
      formatArchivalDateCore(dateInput, language, options),
    [language]
  );

  const formatRelativeTime = useCallback(
    (
      dateInput: Date | string | number,
      options?: { capitalized?: boolean; fallbackShortDate?: boolean }
    ) => formatRelativeTimeCore(dateInput, language, options),
    [language]
  );

  return {
    t,
    language: language as Language,
    setLanguage,
    formatDate,
    formatArchivalDate,
    formatRelativeTime,
  };
}
