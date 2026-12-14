'use client';

import { useEffect, useState, Suspense, useCallback, useRef, useMemo } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import PosterIcon, { LEVEL_PALETTE } from '@/components/PosterIcon';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { ChevronLeftIcon, ChevronRightIcon } from '@/components/ui/ArchivalIcons';
import { getRarityTheme } from '@/lib/rarity';
import { EASE_FOLIO } from '@/lib/motion';
import { getPosterLevelLabel, useT } from '@/lib/i18n';

interface PosterSpecies {
  id: number | null;
  name: string;
  scientific_name: string | null;
  body_length_cm: number | null;
  illustration_url: string | null;
  has_illustration: boolean;
  is_seen: boolean;
  is_bonus?: boolean;
  rarity?: string;
}

interface PosterData {
  poster_id: string;
  poster_name: string;
  level: string | null;
  seen_count: number;
  total_count: number;
  species: PosterSpecies[];
}

interface PosterListItem {
  id: string;
  name: string;
  icon: string;
}

interface PlacedSpecimen {
  species: PosterSpecies;
  x: number;
  y: number;
  size: number;
  index: number;
}

// Deterministic pseudo-random helper in [-1, 1] for subtle organic scatter
function seededOffset(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return (x - Math.floor(x)) * 2 - 1;
}

/**
 * Arranges transparent species illustrations in a classic staggered naturalist wall-poster
 * composition (alternating 4 / 3 rows on mobile, 5 / 4 on wider screens) with proportional
 * body-length scaling and gentle organic scatter so no specimen clips past the poster frame.
 */
function layoutPosterSpecimens(
  species: PosterSpecies[],
  canvasWidth: number
): { placed: PlacedSpecimen[]; height: number; captionWidth: number } {
  if (species.length === 0) return { placed: [], height: 240, captionWidth: 74 };

  const maxBody = species.reduce((m, s) => Math.max(m, s.body_length_cm || 0), 0) || 1;
  const baseCols = canvasWidth >= 460 ? 5 : 4;
  const marginX = 16;
  const usableW = Math.max(240, canvasWidth - marginX * 2);
  const colStep = usableW / baseCols;
  const maxSlotSize = Math.min(104, colStep * 1.06);
  const minSlotSize = Math.max(52, colStep * 0.62);

  // Partition species into alternating rows: baseCols, baseCols - 1, baseCols, ...
  const rows: { species: PosterSpecies; index: number }[][] = [];
  let cursor = 0;
  let rowIdx = 0;
  while (cursor < species.length) {
    const count =
      rowIdx % 2 === 1 && species.length - cursor >= baseCols - 1 ? baseCols - 1 : baseCols;
    const slice: { species: PosterSpecies; index: number }[] = [];
    for (let k = 0; k < count && cursor < species.length; k++, cursor++) {
      slice.push({ species: species[cursor], index: cursor });
    }
    rows.push(slice);
    rowIdx++;
  }

  const placed: PlacedSpecimen[] = [];
  let currentY = 18;

  rows.forEach((row, r) => {
    const isOffsetRow = r % 2 === 1 && row.length === baseCols - 1;
    // Compute sizes for this row using square-root proportional scaling
    const rowItems = row.map(({ species: sp, index }) => {
      const ratio = sp.body_length_cm ? Math.sqrt(sp.body_length_cm / maxBody) : 0.68;
      const size = Math.round(
        minSlotSize + (maxSlotSize - minSlotSize) * Math.min(1, Math.max(0, ratio))
      );
      return { species: sp, index, size };
    });

    const rowMaxSize = Math.max(...rowItems.map((it) => it.size));
    const centerY = currentY + rowMaxSize * 0.52;

    rowItems.forEach((item, c) => {
      const rowCols = row.length;
      let cx: number;
      if (isOffsetRow) {
        // Nest directly between the columns of the wider row above/below
        cx = marginX + (c + 1) * colStep;
      } else if (rowCols < baseCols) {
        // Center incomplete final row harmoniously
        const totalRowW = rowCols * colStep;
        const startX = (canvasWidth - totalRowW) / 2;
        cx = startX + (c + 0.5) * colStep;
      } else {
        cx = marginX + (c + 0.5) * colStep;
      }

      // Gentle deterministic organic scatter within safe bounds
      const jitterX = seededOffset(item.index * 3 + 1) * Math.min(3.5, colStep * 0.04);
      const jitterY = seededOffset(item.index * 5 + 7) * 5;

      const half = item.size / 2;
      const clampedX = Math.max(half + 6, Math.min(canvasWidth - half - 6, cx + jitterX));

      placed.push({
        species: item.species,
        x: clampedX,
        y: centerY + jitterY,
        size: item.size,
        index: item.index,
      });
    });

    // Tight interlocking vertical step typical of natural history posters
    currentY += rowMaxSize * 0.88 + 22;
  });

  const captionWidth = Math.max(66, Math.min(82, Math.floor(colStep - 6)));
  return { placed, height: Math.max(240, Math.ceil(currentY + 14)), captionWidth };
}

function PosterDetailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { t, language } = useT();
  const [posterData, setPosterData] = useState<PosterData | null>(null);
  const [posterError, setPosterError] = useState<string | null>(null);
  const [posterList, setPosterList] = useState<PosterListItem[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isRateLimited, setIsRateLimited] = useState(false);
  const [generationTick, setGenerationTick] = useState(0);
  const canvasRef = useRef<HTMLDivElement>(null);
  const mountedRef = useRef(true);
  const isGeneratingRef = useRef(false);
  const rateLimitedRef = useRef(false);
  const activePosterIdRef = useRef<string>('');
  const attemptedSpeciesIdsRef = useRef<Set<number>>(new Set());
  const [canvasWidth, setCanvasWidth] = useState(340);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const posterId = searchParams.get('id') || '';

  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth;
      if (w > 0) setCanvasWidth(w);
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [posterData]);

  const fetchPosterData = useCallback(async (id: string, signal?: AbortSignal) => {
    setPosterError(null);
    try {
      const response = await api.get(endpoints.poster.data(id), { signal });
      if (signal?.aborted || activePosterIdRef.current !== id) return;
      setPosterData(response.data);
    } catch (error: any) {
      if (signal?.aborted || error?.code === 'ERR_CANCELED' || activePosterIdRef.current !== id) {
        return;
      }
      console.error('Failed to fetch poster data:', error);
      setPosterError(t('poster.loadError'));
    }
  }, [t]);

  // Fetch poster list on auth ready or language change
  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    let cancelled = false;
    api
      .get(endpoints.poster.list)
      .then((response) => {
        if (!cancelled) {
          setPosterList(response.data || []);
        }
      })
      .catch((error) => {
        console.error('Failed to fetch poster list:', error);
      });

    return () => {
      cancelled = true;
    };
  }, [authState.isLoading, authState.userToken, language, router]);

  // Single source of truth for fetching poster data when posterId or language changes, with race cancellation
  useEffect(() => {
    if (authState.isLoading || !authState.userToken || !posterId) return;

    activePosterIdRef.current = posterId;
    const controller = new AbortController();
    setPosterData(null);
    setPosterError(null);

    fetchPosterData(posterId, controller.signal);

    return () => {
      controller.abort();
    };
  }, [authState.isLoading, authState.userToken, posterId, language, fetchPosterData]);

  const currentIndex = useMemo(() => {
    if (!posterList.length) return -1;
    return posterList.findIndex((p) => p.id === posterId);
  }, [posterList, posterId]);

  const navigateToPoster = (index: number) => {
    if (index >= 0 && index < posterList.length) {
      const newId = posterList[index].id;
      router.replace(`/poster/detail?id=${encodeURIComponent(newId)}`);
    }
  };

  // Generate missing illustrations sequentially with a ref re-entrancy lock, per-species
  // attempt guard, 60s timeout, and immediate stop on HTTP 429 rate limits.
  useEffect(() => {
    if (!posterData || isGeneratingRef.current || rateLimitedRef.current) return;
    if (posterData.poster_id !== activePosterIdRef.current) return;

    const missingSpecies = posterData.species.find(
      (s) => s.id && !s.has_illustration && !attemptedSpeciesIdsRef.current.has(s.id)
    );
    if (!missingSpecies || !missingSpecies.id) return;

    const targetSpeciesId = missingSpecies.id;
    const targetPosterId = posterData.poster_id;
    attemptedSpeciesIdsRef.current.add(targetSpeciesId);
    isGeneratingRef.current = true;
    setIsGenerating(true);

    api
      .post(endpoints.species.generateIllustration(targetSpeciesId), {}, { timeout: 60000 })
      .then(() => {
        if (mountedRef.current && activePosterIdRef.current === targetPosterId) {
          return fetchPosterData(targetPosterId);
        }
      })
      .catch((error: any) => {
        console.error('Failed to generate illustration:', error);
        if (error?.response?.status === 429) {
          rateLimitedRef.current = true;
          if (mountedRef.current) {
            setIsRateLimited(true);
          }
        }
      })
      .finally(() => {
        isGeneratingRef.current = false;
        if (mountedRef.current) {
          setIsGenerating(false);
          if (!rateLimitedRef.current) {
            setGenerationTick((t) => t + 1);
          }
        }
      });
  }, [posterData, generationTick, fetchPosterData]);

  const { placed, height: canvasHeight, captionWidth } = useMemo(
    () => layoutPosterSpecimens(posterData?.species || [], canvasWidth),
    [posterData?.species, canvasWidth]
  );

  if (authState.isLoading || !authState.userToken) return null;

  const levelPalette = posterData?.level
    ? LEVEL_PALETTE[posterData.level as keyof typeof LEVEL_PALETTE] || LEVEL_PALETTE.none
    : LEVEL_PALETTE.none;
  const progressPct =
    posterData && posterData.total_count > 0
      ? Math.min(100, (posterData.seen_count / posterData.total_count) * 100)
      : 0;

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar
        onBack={() => router.back()}
        title={t('poster.title')}
        rightSlot={
          posterList.length > 1 ? (
            <div className="flex items-center gap-0.5">
              <button
                type="button"
                onClick={() => navigateToPoster(currentIndex - 1)}
                disabled={currentIndex <= 0}
                aria-label={t('poster.prevAria')}
                className="p-1.5 text-ink/80 hover:text-oxblood disabled:opacity-30 transition-colors"
              >
                <ChevronLeftIcon size={18} />
              </button>
              <button
                type="button"
                onClick={() => navigateToPoster(currentIndex + 1)}
                disabled={currentIndex < 0 || currentIndex >= posterList.length - 1}
                aria-label={t('poster.nextAria')}
                className="p-1.5 text-ink/80 hover:text-oxblood disabled:opacity-30 transition-colors"
              >
                <ChevronRightIcon size={18} />
              </button>
            </div>
          ) : undefined
        }
      />

      <div className="max-w-xl mx-auto px-3 pt-3.5">
        {posterError ? (
          <div role="alert" className="folio-double-frame max-w-sm mx-auto px-7 py-10 text-center mt-8">
            <p className="font-old-standard text-xl text-ink mb-2">
              {t('poster.unableToOpen')}
            </p>
            <p className="font-garamond italic text-base text-madder mb-6">
              {posterError}
            </p>
            <button
              type="button"
              onClick={() => posterId && fetchPosterData(posterId)}
              className="btn-primary text-base py-2.5 px-6"
            >
              {t('common.tryAgain')}
            </button>
          </div>
        ) : posterData ? (
          <motion.div
            key={posterData.poster_id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, ease: EASE_FOLIO }}
            className="folio-double-frame px-3 pt-6 pb-5 sm:px-5"
          >
            {/* Vintage wall-poster header */}
            <header className="text-center mb-3 px-2">
              <div className="flex justify-center mb-2.5">
                <PosterIcon
                  posterId={posterData.poster_id}
                  posterName={posterData.poster_name}
                  level={posterData.level}
                  seenCount={posterData.seen_count}
                  totalCount={posterData.total_count}
                  size={58}
                  showLabel={false}
                />
              </div>

              <h1 className="text-[26px] font-old-standard tracking-[0.08em] text-ink leading-tight">
                {posterData.poster_name}
              </h1>

              {posterData.level && (
                <p
                  className="text-[11px] font-old-standard uppercase tracking-[0.26em] mt-1 font-bold"
                  style={{ color: levelPalette.ring }}
                >
                  {getPosterLevelLabel(posterData.level, language)}
                </p>
              )}

              <RuleDivider className="my-2.5" width="sm" />

              <p className="text-sm font-garamond italic text-ink-soft tabular-nums">
                {t('poster.observedCount', {
                  seen: posterData.seen_count,
                  total: posterData.total_count,
                })}
              </p>

              <div className="max-w-[180px] mx-auto mt-2">
                <div
                  className="h-1.5 overflow-hidden border border-ink/15"
                  style={{ backgroundColor: `${levelPalette.ring}1a` }}
                >
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${progressPct}%` }}
                    transition={{ duration: 0.75, ease: EASE_FOLIO }}
                    className="h-full"
                    style={{ backgroundColor: levelPalette.ring }}
                  />
                </div>
              </div>
            </header>

            {isGenerating ? (
              <p className="text-center mb-2 text-xs font-garamond italic text-ink-muted">
                {t('poster.sketchingRemaining')}
              </p>
            ) : isRateLimited ? (
              <p className="text-center mb-2 text-xs font-garamond italic text-ink-muted">
                {t('poster.quotaReached')}
              </p>
            ) : null}

            {/* Scattered vintage naturalist poster field — proportional transparent illustrations & silhouettes */}
            <div
              ref={canvasRef}
              className="relative w-full mx-auto"
              style={{ height: canvasHeight }}
            >
              {placed.map(({ species, x, y, size, index }) => {
                const imgUrl = resolveMediaUrl(species.illustration_url);
                const rarity = getRarityTheme(species.rarity, language);
                const isInteractive = Boolean(species.is_seen && species.id);
                const tooltipText = species.is_seen
                  ? `${species.name}${species.scientific_name ? ` (${species.scientific_name})` : ''}`
                  : t('poster.unobservedSpecies');

                const specimenContent = (
                  <>
                    <div
                      className="relative flex items-center justify-center"
                      style={{ width: size, height: size }}
                    >
                      {imgUrl ? (
                        <Image
                          src={imgUrl}
                          alt={species.is_seen ? species.name : t('poster.unobservedSpecies')}
                          width={size}
                          height={size}
                          className="w-full h-full object-contain"
                          style={
                            species.is_seen
                              ? { filter: 'drop-shadow(0 3px 6px rgba(36,25,17,0.16))' }
                              : { filter: 'brightness(0) sepia(0.28) opacity(0.58)' }
                          }
                        />
                      ) : (
                        <div
                          className="rounded-full border border-dashed border-ink/25 flex items-center justify-center text-ink-faint font-old-standard text-xs"
                          style={{ width: size * 0.58, height: size * 0.58 }}
                        >
                          ?
                        </div>
                      )}
                    </div>

                    {species.is_seen && (
                      <span
                        className="text-[10.5px] text-center font-garamond leading-[1.15] mt-0.5 line-clamp-2 px-0.5"
                        style={{ color: rarity.hex, maxWidth: captionWidth }}
                      >
                        {species.name}
                      </span>
                    )}
                  </>
                );

                return (
                  <div
                    key={species.id ?? index}
                    className={`absolute ${species.is_seen ? 'z-10 hover:z-20 focus-within:z-20' : 'z-0'}`}
                    style={{
                      left: x,
                      top: y,
                      width: Math.max(76, size + 10),
                      transform: 'translate(-50%, -50%)',
                    }}
                  >
                    <motion.div
                      initial={{ opacity: 0, scale: 0.9 }}
                      animate={{ opacity: 1, scale: 1 }}
                      transition={{
                        duration: 0.4,
                        delay: Math.min(index * 0.025, 0.45),
                        ease: EASE_FOLIO,
                      }}
                      whileHover={isInteractive ? { scale: 1.09, y: -3 } : undefined}
                      className="flex flex-col items-center select-none"
                    >
                      {isInteractive ? (
                        <Link
                          href={`/species/detail?id=${species.id}`}
                          title={tooltipText}
                          aria-label={t('poster.viewSpeciesAria', { name: tooltipText })}
                          className="flex flex-col items-center rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-oxblood"
                        >
                          {specimenContent}
                        </Link>
                      ) : (
                        <div title={tooltipText} className="flex flex-col items-center">
                          {specimenContent}
                        </div>
                      )}
                    </motion.div>
                  </div>
                );
              })}
            </div>

            {/* Quiet poster footer */}
            <footer className="mt-3 pt-2.5 border-t border-ink/12 flex items-center justify-between text-[11px] font-garamond italic text-ink-muted px-1">
              <span>{posterData.poster_name}</span>
              <span className="tabular-nums">
                {t('poster.footerCount', {
                  seen: posterData.seen_count,
                  total: posterData.total_count,
                })}
              </span>
            </footer>
          </motion.div>
        ) : (
          <div className="flex justify-center py-24">
            <LoadingSpinner label={t('poster.opening')} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function PosterDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="page-background min-h-screen flex items-center justify-center">
          <LoadingSpinner />
        </div>
      }
    >
      <PosterDetailContent />
    </Suspense>
  );
}
