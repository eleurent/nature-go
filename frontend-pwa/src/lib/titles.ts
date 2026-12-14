import type { Language } from '@/lib/i18nCore';

export const TITLES: Record<number, string> = {
  1: 'Scout',
  2: 'Field assistant',
  3: 'Apprentice naturalist',
  4: 'Undergraduate',
  5: 'PhD candidate',
  6: 'Postdoctoral fellow',
  7: 'Assistant professor',
  8: 'Associate professor',
  9: 'Professor',
  10: 'Distinguished professor',
};

export const TITLES_FR: Record<number, string> = {
  1: 'Éclaireur',
  2: 'Aide de terrain',
  3: 'Apprenti naturaliste',
  4: 'Étudiant naturaliste',
  5: 'Doctorant',
  6: 'Chercheur postdoctoral',
  7: 'Maître de conférences',
  8: 'Professeur associé',
  9: 'Professeur',
  10: 'Professeur émérite',
};

export function getTitle(level: number, language: Language = 'en'): string {
  const table = language === 'fr' ? TITLES_FR : TITLES;
  if (level <= 1) return table[1];
  return table[level] || table[10];
}
