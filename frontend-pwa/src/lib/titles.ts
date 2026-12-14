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

export function getTitle(level: number): string {
  if (level <= 1) return TITLES[1];
  return TITLES[level] || TITLES[10];
}
