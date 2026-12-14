import { en, TranslationKey } from './translations/en';
import { fr } from './translations/fr';

export type { TranslationKey };
export type Language = 'en' | 'fr';

export const SUPPORTED_LANGUAGES: readonly Language[] = ['en', 'fr'] as const;
export const SETTINGS_STORAGE_KEY = 'natureGoSettings';

const TRANSLATIONS: Record<Language, Record<TranslationKey, string>> = {
  en,
  fr,
};

export function parseSupportedLanguage(value?: string | null): Language | null {
  if (typeof value !== 'string') return null;
  const primary = value.trim().toLowerCase().replace(/_/g, '-').split('-', 1)[0];
  if (primary === 'fr') return 'fr';
  if (primary === 'en') return 'en';
  return null;
}

export function normalizeLanguage(value?: string | null): Language {
  return parseSupportedLanguage(value) ?? 'en';
}

export function isSupportedLanguage(value: unknown): value is Language {
  return value === 'en' || value === 'fr';
}

export function detectBrowserLanguage(): Language {
  if (typeof navigator === 'undefined') return 'en';
  const candidates: string[] = [];
  if (Array.isArray(navigator.languages)) {
    for (const lang of navigator.languages) {
      if (typeof lang === 'string' && lang.trim()) {
        candidates.push(lang);
      }
    }
  }
  if (typeof navigator.language === 'string' && navigator.language.trim()) {
    candidates.push(navigator.language);
  }
  for (const candidate of candidates) {
    const matched = parseSupportedLanguage(candidate);
    if (matched) return matched;
  }
  return 'en';
}

let activeLanguage: Language | null = null;

function readInitialLanguageFromStorage(): Language {
  if (typeof window === 'undefined') return 'en';
  try {
    const raw = window.localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as {
        language?: unknown;
        languageExplicit?: unknown;
      };
      if (parsed?.languageExplicit !== false && isSupportedLanguage(parsed?.language)) {
        return parsed.language;
      }
    }
  } catch {
    // Ignore storage read failures
  }
  return detectBrowserLanguage();
}

export function getCurrentLanguage(): Language {
  if (activeLanguage) return activeLanguage;
  if (typeof window !== 'undefined') {
    activeLanguage = readInitialLanguageFromStorage();
    return activeLanguage;
  }
  return 'en';
}

export function setCurrentLanguage(lang: Language): void {
  activeLanguage = normalizeLanguage(lang);
  if (typeof document !== 'undefined') {
    document.documentElement.lang = activeLanguage;
  }
}

export function translate(
  language: Language,
  key: TranslationKey,
  params?: Record<string, string | number>
): string {
  const dictionary = TRANSLATIONS[language] ?? TRANSLATIONS.en;
  let template = dictionary[key] ?? TRANSLATIONS.en[key] ?? key;

  if (params) {
    for (const [paramKey, paramValue] of Object.entries(params)) {
      template = template.replace(new RegExp(`\\{${paramKey}\\}`, 'g'), String(paramValue));
    }
  }

  return template;
}

export function getLocale(language: Language): string {
  return language === 'fr' ? 'fr-FR' : 'en-US';
}

export function formatDate(
  dateInput: Date | string | number,
  language: Language,
  options?: Intl.DateTimeFormatOptions
): string {
  const dateObj = dateInput instanceof Date ? new Date(dateInput.getTime()) : new Date(dateInput);
  if (Number.isNaN(dateObj.getTime())) {
    return translate(language, 'time.undated');
  }
  return new Intl.DateTimeFormat(getLocale(language), options).format(dateObj);
}

export function formatArchivalDate(
  dateInput: Date | string | number,
  language: Language,
  options?: Intl.DateTimeFormatOptions
): string {
  const dateObj = dateInput instanceof Date ? new Date(dateInput.getTime()) : new Date(dateInput);
  if (Number.isNaN(dateObj.getTime())) {
    return translate(language, 'time.undated');
  }
  dateObj.setFullYear(dateObj.getFullYear() - 200);
  return new Intl.DateTimeFormat(getLocale(language), options).format(dateObj);
}

export function formatRelativeTime(
  dateInput: Date | string | number,
  language: Language,
  options?: { capitalized?: boolean; fallbackShortDate?: boolean }
): string {
  const date = dateInput instanceof Date ? dateInput : new Date(dateInput);
  const timeMs = date.getTime();
  if (Number.isNaN(timeMs)) {
    return translate(language, 'time.undated');
  }
  const diffMs = Math.max(0, Date.now() - timeMs);
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) {
    return translate(language, options?.capitalized ? 'time.justNowCap' : 'time.justNow');
  }
  if (diffMin < 60) {
    const label = translate(language, 'time.minutesAgo', { count: diffMin });
    return options?.capitalized ? label.charAt(0).toUpperCase() + label.slice(1) : label;
  }
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) {
    const label = translate(language, 'time.hoursAgo', { count: diffHours });
    return options?.capitalized ? label.charAt(0).toUpperCase() + label.slice(1) : label;
  }
  const diffDays = Math.floor(diffHours / 24);
  if (options?.fallbackShortDate && diffDays >= 7) {
    return formatDate(date, language, { month: 'short', day: 'numeric' });
  }
  const label = translate(language, 'time.daysAgo', { count: diffDays });
  return options?.capitalized ? label.charAt(0).toUpperCase() + label.slice(1) : label;
}

export function getDisciplineLabel(type: string, language: Language): string {
  if (type === 'bird') return translate(language, 'discipline.bird');
  if (type === 'insect') return translate(language, 'discipline.insect');
  return translate(language, 'discipline.plant');
}

export function getSpeciesGroupLabel(
  type: string,
  language: Language,
  options?: { plural?: boolean }
): string {
  const plural = options?.plural ?? false;
  if (type === 'bird') return translate(language, plural ? 'group.birds' : 'group.bird');
  if (type === 'plant') return translate(language, plural ? 'group.plants' : 'group.plant');
  if (type === 'insect') return translate(language, plural ? 'group.insects' : 'group.insect');
  return translate(language, 'group.all');
}

export function getOrganLabel(organ: string, language: Language): string {
  switch (organ) {
    case 'auto':
      return translate(language, 'organ.auto');
    case 'leaf':
      return translate(language, 'organ.leaf');
    case 'flower':
      return translate(language, 'organ.flower');
    case 'fruit':
      return translate(language, 'organ.fruit');
    case 'bark':
      return translate(language, 'organ.bark');
    case 'whole':
      return translate(language, 'organ.whole');
    default:
      return organ ? organ.charAt(0).toUpperCase() + organ.slice(1) : '';
  }
}

export function getPosterLevelLabel(
  level: string | null | undefined,
  language: Language
): string {
  if (!level) return '';
  switch (level) {
    case 'Bronze':
      return translate(language, 'posterLevel.bronze');
    case 'Silver':
      return translate(language, 'posterLevel.silver');
    case 'Gold':
      return translate(language, 'posterLevel.gold');
    default:
      return level;
  }
}

export function getDifficultyLabel(difficulty: string, language: Language): string {
  switch (difficulty) {
    case 'Easy':
      return translate(language, 'difficulty.easy');
    case 'Medium':
      return translate(language, 'difficulty.medium');
    case 'Hard':
      return translate(language, 'difficulty.hard');
    default:
      return difficulty;
  }
}
