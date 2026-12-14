'use client';

import { useEffect, useState, Suspense, useMemo, useCallback, useRef } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import {
  getCachedMediaObjectUrl,
  getCachedSpeciesList,
  isNetworkError,
} from '@/lib/offlineCache';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { MagnifierIcon, CloseIcon } from '@/components/ui/ArchivalIcons';
import { getRarityTheme } from '@/lib/rarity';
import { EASE_FOLIO, SPRING_TACTILE, useSkipEntrance } from '@/lib/motion';
import { getDisciplineLabel, useT } from '@/lib/i18n';

interface Species {
  id: number;
  display_name: string;
  scientificNameWithoutAuthor?: string;
  illustration_url: string | null;
  rarity: string;
}

const RARITY_ORDER = ['Very Common', 'Common', 'Uncommon', 'Rare', 'Legendary'];

function SpeciesListContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const isOnline = useOnlineStatus();
  const { t, language } = useT();
  const skipEntrance = useSkipEntrance();
  const urlRarity = searchParams.get('rarity') || 'all';
  const [speciesList, setSpeciesList] = useState<Species[] | null>(null);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [isOfflineCopy, setIsOfflineCopy] = useState(false);
  const [cachedImageUrls, setCachedImageUrls] = useState<Record<number, string>>({});
  const cachedObjectUrlsRef = useRef<string[]>([]);
  const [rarityFilter, setRarityFilter] = useState<string>(urlRarity);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [brokenImages, setBrokenImages] = useState<Record<number, boolean>>({});

  const closeSearch = useCallback(() => {
    setIsSearchOpen(false);
    setSearchQuery('');
  }, []);

  const toggleSearch = useCallback(() => {
    if (isSearchOpen) {
      closeSearch();
    } else {
      setIsSearchOpen(true);
    }
  }, [isSearchOpen, closeSearch]);

  useEffect(() => {
    if (!isSearchOpen) return;
    searchInputRef.current?.focus();
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        closeSearch();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isSearchOpen, closeSearch]);

  const revokeCachedObjectUrls = useCallback(() => {
    for (const url of cachedObjectUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    cachedObjectUrlsRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      revokeCachedObjectUrls();
    };
  }, [revokeCachedObjectUrls]);

  useEffect(() => {
    setRarityFilter(urlRarity);
  }, [urlRarity]);

  const handleRarityFilterChange = (nextRarity: string) => {
    setRarityFilter(nextRarity);
    const params = new URLSearchParams(searchParams.toString());
    if (nextRarity === 'all') {
      params.delete('rarity');
    } else {
      params.set('rarity', nextRarity);
    }
    const qs = params.toString();
    router.replace(qs ? `/species?${qs}` : '/species', { scroll: false });
  };

  const type = searchParams.get('type') || 'plant';
  const collectionTitle = getDisciplineLabel(type, language);
  const disciplineImage =
    type === 'bird'
      ? '/images/ornithology.png'
      : type === 'insect'
        ? '/images/entomology.png'
        : '/images/botany.png';
  const emptyPrompt =
    type === 'bird'
      ? t('species.emptyBird')
      : type === 'insect'
        ? t('species.emptyInsect')
        : t('species.emptyPlant');

  const hydrateCachedImages = useCallback(
    async (items: Species[], signal?: { cancelled: boolean }) => {
      revokeCachedObjectUrls();
      const map: Record<number, string> = {};
      const created: string[] = [];
      await Promise.all(
        items.map(async (s) => {
          if (!s.illustration_url) return;
          const objectUrl = await getCachedMediaObjectUrl(s.illustration_url);
          if (objectUrl) {
            if (signal?.cancelled) {
              URL.revokeObjectURL(objectUrl);
              return;
            }
            created.push(objectUrl);
            map[s.id] = objectUrl;
          }
        })
      );
      if (signal?.cancelled) {
        for (const url of created) URL.revokeObjectURL(url);
        return;
      }
      cachedObjectUrlsRef.current = created;
      setCachedImageUrls(map);
    },
    [revokeCachedObjectUrls]
  );

  const loadSpeciesList = useCallback(
    async (signal?: { cancelled: boolean }) => {
      setSpeciesList(null);
      setFetchError(null);
      setIsOfflineCopy(false);
      setBrokenImages({});
      revokeCachedObjectUrls();
      setCachedImageUrls({});

      const loadFromOfflineCache = async (): Promise<boolean> => {
        const cached = await getCachedSpeciesList(type);
        if (signal?.cancelled) return true;
        if (cached !== null) {
          setSpeciesList(cached);
          setIsOfflineCopy(true);
          hydrateCachedImages(cached, signal);
          return true;
        }
        return false;
      };

      if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        const loaded = await loadFromOfflineCache();
        if (!loaded && !signal?.cancelled) {
          setFetchError(t('species.offlineNotSaved'));
        }
        return;
      }

      try {
        const response = await api.get(endpoints.species.list(type));
        if (!signal?.cancelled) {
          setSpeciesList(response.data);
          setIsOfflineCopy(false);
        }
      } catch (error) {
        console.error('Failed to fetch species list:', error);
        if (isNetworkError(error)) {
          const loaded = await loadFromOfflineCache();
          if (loaded) return;
        }
        if (!signal?.cancelled) {
          setFetchError(t('species.loadError'));
        }
      }
    },
    [type, language, hydrateCachedImages, revokeCachedObjectUrls, t]
  );

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    const signal = { cancelled: false };
    setSearchQuery('');
    setIsSearchOpen(false);
    loadSpeciesList(signal);

    return () => {
      signal.cancelled = true;
    };
  }, [authState.isLoading, authState.userToken, router, loadSpeciesList]);

  const rarityCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    if (!speciesList) return counts;
    for (const s of speciesList) {
      const normalized = s.rarity === 'Very Common' ? 'Common' : s.rarity;
      counts[normalized] = (counts[normalized] || 0) + 1;
    }
    return counts;
  }, [speciesList]);

  const availableRarities = useMemo(() => {
    return RARITY_ORDER.filter((r) => r !== 'Very Common' && (rarityCounts[r] || 0) > 0);
  }, [rarityCounts]);

  const effectiveRarityFilter =
    speciesList !== null && rarityFilter !== 'all' && !availableRarities.includes(rarityFilter)
      ? 'all'
      : rarityFilter;

  useEffect(() => {
    if (speciesList === null) return;
    if (rarityFilter !== 'all' && !availableRarities.includes(rarityFilter)) {
      setRarityFilter('all');
      if (searchParams.has('rarity')) {
        const params = new URLSearchParams(searchParams.toString());
        params.delete('rarity');
        const qs = params.toString();
        router.replace(qs ? `/species?${qs}` : '/species', { scroll: false });
      }
    }
  }, [speciesList, rarityFilter, availableRarities, searchParams, router]);

  const filteredSpecies = useMemo(() => {
    if (!speciesList) return [];
    const q = searchQuery.trim().toLowerCase();

    let list = speciesList;
    if (effectiveRarityFilter !== 'all') {
      list = list.filter((s) => {
        const normalized = s.rarity === 'Very Common' ? 'Common' : s.rarity;
        return normalized === effectiveRarityFilter;
      });
    }
    if (q) {
      list = list.filter((s) => {
        const common = (s.display_name || '').toLowerCase();
        const scientific = (s.scientificNameWithoutAuthor || '').toLowerCase();
        return common.includes(q) || scientific.includes(q);
      });
    }

    return list;
  }, [speciesList, effectiveRarityFilter, searchQuery]);

  if (authState.isLoading || !authState.userToken) return null;

  const canSearch = Boolean(speciesList && speciesList.length > 0);

  return (
    <div className="page-background min-h-screen pb-14">
      <TopBar
        onBack={() => router.back()}
        rightSlot={
          canSearch ? (
            <motion.button
              type="button"
              whileTap={{ scale: 0.94 }}
              transition={SPRING_TACTILE}
              onClick={toggleSearch}
              aria-label={isSearchOpen ? t('species.closeSearchAria') : t('species.openSearchAria')}
              aria-expanded={isSearchOpen}
              aria-controls="species-search-bar"
              className={`inline-flex items-center justify-center w-9 h-9 -mr-1.5 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-oxblood/60 ${
                isSearchOpen
                  ? 'text-oxblood bg-ink/[0.06]'
                  : 'text-ink/75 hover:text-oxblood hover:bg-ink/[0.04]'
              }`}
            >
              <MagnifierIcon size={18} />
            </motion.button>
          ) : undefined
        }
      />

      <div className="max-w-2xl mx-auto px-4 pt-4">
        <motion.header
          initial={skipEntrance ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.36, ease: EASE_FOLIO }}
          className="text-center mb-5"
        >
          <h1 className="text-[30px] font-old-standard tracking-[0.14em] uppercase text-ink leading-none">
            {collectionTitle}
          </h1>
          <RuleDivider className="my-3" width="sm" />
          {speciesList !== null && (
            <p className="font-garamond italic text-base text-ink-soft tabular-nums">
              {(() => {
                const hasSearch = Boolean(searchQuery.trim());
                const hasRarity = effectiveRarityFilter !== 'all';
                if (!hasRarity && !hasSearch) {
                  return speciesList.length === 1
                    ? t('species.countOne')
                    : t('species.countMany', { count: speciesList.length });
                }
                if (!hasRarity && hasSearch) {
                  return filteredSpecies.length === 1
                    ? t('species.countMatchingOne')
                    : t('species.countMatchingMany', { count: filteredSpecies.length });
                }
                const rarityLabel =
                  language === 'fr'
                    ? getRarityTheme(effectiveRarityFilter, language).label
                    : getRarityTheme(effectiveRarityFilter, language).label.toLowerCase();
                if (hasSearch) {
                  return filteredSpecies.length === 1
                    ? t('species.countRarityMatchingOne', { rarity: rarityLabel })
                    : t('species.countRarityMatchingMany', {
                        count: filteredSpecies.length,
                        rarity: rarityLabel,
                      });
                }
                return filteredSpecies.length === 1
                  ? t('species.countRarityRecordedOne', { rarity: rarityLabel })
                  : t('species.countRarityRecordedMany', {
                      count: filteredSpecies.length,
                      rarity: rarityLabel,
                    });
              })()}
            </p>
          )}
          {isOfflineCopy && (
            <div
              role="status"
              className="mt-2.5 inline-flex items-center gap-2 px-3 py-1 rounded-[3px] border border-ink/18 bg-vellum-tint/80 text-xs font-garamond italic text-ink-soft"
            >
              <span>{t('species.offlineCopy')}</span>
              {isOnline && (
                <>
                  <span className="text-ink/25 not-italic" aria-hidden="true">·</span>
                  <button
                    type="button"
                    onClick={() => loadSpeciesList()}
                    className="not-italic font-medium text-oxblood hover:underline underline-offset-2"
                  >
                    {t('common.refresh')}
                  </button>
                </>
              )}
            </div>
          )}
        </motion.header>

        {/* Expandable discreet search bar */}
        <AnimatePresence initial={false}>
          {isSearchOpen && canSearch && (
            <motion.div
              key="species-search"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.22, ease: EASE_FOLIO }}
              className="overflow-hidden"
            >
              <div id="species-search-bar" className="mb-4 max-w-md mx-auto">
                <div className="relative flex items-center border-b border-ink/25 focus-within:border-oxblood transition-colors bg-vellum-tint/50 rounded-t-[3px] px-2.5">
                  <MagnifierIcon size={15} className="text-ink-muted flex-shrink-0 mr-2" />
                  <input
                    ref={searchInputRef}
                    type="text"
                    autoFocus
                    enterKeyHint="search"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder={t('species.searchPlaceholder')}
                    aria-label={t('species.searchAria')}
                    className="w-full py-1.5 bg-transparent font-garamond text-base text-ink placeholder:text-ink-muted focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={closeSearch}
                    aria-label={t('species.closeSearchAria')}
                    className="ml-1.5 p-1 rounded-full text-ink-muted hover:text-oxblood transition-colors flex-shrink-0 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-oxblood/60"
                  >
                    <CloseIcon size={15} />
                  </button>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Minimalist book-index rarity filter */}
        {speciesList && availableRarities.length > 1 && (
          <div className="border-b border-ink/15 mb-5 overflow-x-auto overflow-y-hidden no-scrollbar">
            <div className="flex items-center justify-center gap-4 min-w-max mx-auto px-1">
              {[
                { key: 'all', label: `${t('group.all')} (${speciesList.length})` },
                ...availableRarities.map((r) => ({
                  key: r,
                  label: `${getRarityTheme(r, language).label} (${rarityCounts[r] || 0})`,
                })),
              ].map((tab) => {
                const active = effectiveRarityFilter === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => handleRarityFilterChange(tab.key)}
                    className={`relative pb-2.5 text-sm font-garamond tabular-nums transition-colors whitespace-nowrap ${
                      active ? 'text-oxblood font-semibold' : 'text-ink-muted hover:text-ink'
                    }`}
                  >
                    {tab.label}
                    {active && (
                      <motion.span
                        layoutId="speciesRarityUnderline"
                        transition={SPRING_TACTILE}
                        className="absolute left-0 right-0 bottom-0 h-[1.5px] bg-oxblood"
                      />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {fetchError ? (
          <div
            role="alert"
            className="folio-double-frame max-w-sm mx-auto px-7 py-10 text-center mt-8"
          >
            <p className="text-xl font-old-standard text-ink mb-2">
              {t('species.unableToLoad')}
            </p>
            <p className="text-base font-garamond italic text-madder mb-6">
              {fetchError}
            </p>
            <button
              type="button"
              onClick={() => loadSpeciesList()}
              className="btn-primary text-base py-2.5 px-6"
            >
              {t('common.tryAgain')}
            </button>
          </div>
        ) : speciesList === null ? (
          <div className="flex justify-center py-20">
            <LoadingSpinner label={t('species.loading')} />
          </div>
        ) : speciesList.length === 0 ? (
          <motion.div
            initial={skipEntrance ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="folio-double-frame max-w-sm mx-auto px-7 py-12 text-center mt-8"
          >
            <div className="w-20 h-20 mx-auto mb-4 opacity-50">
              <Image
                src={disciplineImage}
                alt=""
                width={80}
                height={80}
                className="object-contain mix-blend-multiply"
              />
            </div>
            <p className="text-xl font-old-standard text-ink mb-2">
              {t('species.emptyTitle')}
            </p>
            <p className="text-base font-garamond italic text-ink-soft mb-6">
              {emptyPrompt}
            </p>
            <Link
              href={`/camera?type=${encodeURIComponent(type)}`}
              className="btn-primary text-base py-2.5 px-6"
            >
              {t('species.makeObservation')}
            </Link>
          </motion.div>
        ) : filteredSpecies.length === 0 ? (
          <div className="folio-card rounded-xl max-w-sm mx-auto px-6 py-10 text-center mt-6">
            <p className="font-old-standard text-lg text-ink mb-1.5">
              {t('species.noMatchesTitle')}
            </p>
            <p className="font-garamond italic text-base text-ink-soft mb-4">
              {t('species.noMatchesBody')}
            </p>
            <button
              type="button"
              onClick={() => {
                closeSearch();
                handleRarityFilterChange('all');
              }}
              className="btn-secondary text-sm py-2 px-5"
            >
              {t('species.clearFilters')}
            </button>
          </div>
        ) : (
          /* Specimens printed directly onto rag paper without grid borders */
          <div
            key={`${type}-${effectiveRarityFilter}`}
            className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-6"
          >
            {filteredSpecies.map((species, index) => {
              const rarity = getRarityTheme(species.rarity, language);
              const imgUrl =
                cachedImageUrls[species.id] || resolveMediaUrl(species.illustration_url);
              return (
                <motion.div
                  key={species.id}
                  initial={skipEntrance ? false : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{
                    duration: 0.34,
                    delay: Math.min(index * 0.03, 0.35),
                    ease: EASE_FOLIO,
                  }}
                >
                  <Link
                    href={`/species/detail?id=${species.id}`}
                    className="group relative flex flex-col items-center px-2 py-2 h-full rounded transition-colors duration-200 hover:bg-ink/[0.03]"
                  >
                    <div className="w-full aspect-square max-w-[152px] relative mb-1 flex items-center justify-center">
                      {imgUrl && !brokenImages[species.id] ? (
                        <Image
                          src={imgUrl}
                          alt={species.display_name}
                          fill
                          loading="lazy"
                          onError={() =>
                            setBrokenImages((prev) => ({ ...prev, [species.id]: true }))
                          }
                          className="object-contain transition-transform duration-300 ease-out group-hover:-translate-y-1 group-hover:scale-[1.04] drop-shadow-[0_4px_10px_rgba(36,25,17,0.12)]"
                        />
                      ) : (
                        <div className="flex flex-col items-center justify-center opacity-25">
                          <Image
                            src={disciplineImage}
                            alt=""
                            width={74}
                            height={74}
                            className="object-contain"
                          />
                        </div>
                      )}
                    </div>

                    <span className="font-garamond font-medium text-[16px] text-ink text-center leading-snug line-clamp-2 mt-1 group-hover:text-oxblood transition-colors">
                      {species.display_name}
                    </span>

                    <div className="mt-auto pt-1 flex items-center gap-1.5">
                      <span className={`w-1.5 h-1.5 rounded-full ${rarity.dot}`} aria-hidden="true" />
                      <span className={`font-garamond italic text-xs ${rarity.text}`}>
                        {rarity.label}
                      </span>
                    </div>
                  </Link>
                </motion.div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

export default function SpeciesListPage() {
  return (
    <Suspense
      fallback={
        <div className="page-background min-h-screen flex items-center justify-center">
          <LoadingSpinner />
        </div>
      }
    >
      <SpeciesListContent />
    </Suspense>
  );
}
