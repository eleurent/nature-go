import { Language, translate } from '@/lib/i18nCore';

export interface RarityTheme {
  label: string;
  text: string;
  dot: string;
  bg: string;
  border: string;
  hex: string;
}

// 18th-century natural history plate pigments (iron-gall, verdigris, Prussian blue, ochre-gold)
export const RARITY_THEMES: Record<string, RarityTheme> = {
  'Very Common': {
    label: 'Very common',
    text: 'text-ink-soft',
    dot: 'bg-ink-muted',
    bg: 'bg-vellum-deep/75',
    border: 'border-ink/20',
    hex: '#4d3b2c',
  },
  Common: {
    label: 'Common',
    text: 'text-ink-soft',
    dot: 'bg-ink-soft',
    bg: 'bg-vellum-deep/75',
    border: 'border-ink/20',
    hex: '#4d3b2c',
  },
  Uncommon: {
    label: 'Uncommon',
    text: 'text-verdigris',
    dot: 'bg-verdigris',
    bg: 'bg-verdigris-soft/90',
    border: 'border-verdigris/30',
    hex: '#2d5c42',
  },
  Rare: {
    label: 'Rare',
    text: 'text-prussian',
    dot: 'bg-prussian',
    bg: 'bg-prussian-soft/90',
    border: 'border-prussian/30',
    hex: '#244b6e',
  },
  Legendary: {
    label: 'Legendary',
    text: 'text-ochre',
    dot: 'bg-ochre',
    bg: 'bg-ochre-soft/95',
    border: 'border-ochre/35',
    hex: '#7d5210',
  },
};

export function getRarityLabel(rarity?: string | null, language: Language = 'en'): string {
  if (!rarity) return translate(language, 'rarity.common');
  switch (rarity) {
    case 'Very Common':
      return translate(language, 'rarity.veryCommon');
    case 'Common':
      return translate(language, 'rarity.common');
    case 'Uncommon':
      return translate(language, 'rarity.uncommon');
    case 'Rare':
      return translate(language, 'rarity.rare');
    case 'Legendary':
      return translate(language, 'rarity.legendary');
    default:
      return rarity.charAt(0).toUpperCase() + rarity.slice(1).toLowerCase();
  }
}

export function getRarityTheme(
  rarity?: string | null,
  language: Language = 'en'
): RarityTheme {
  const base = rarity ? RARITY_THEMES[rarity] || RARITY_THEMES.Common : RARITY_THEMES.Common;
  return {
    ...base,
    label: getRarityLabel(rarity, language),
  };
}
