'use client';

import { useEffect, useState, Suspense, useCallback, useRef, useMemo } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { api, endpoints, API_URL } from '@/lib/api';
import PosterIcon, { LEVEL_PALETTE } from '@/components/PosterIcon';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { ChevronLeftIcon, ChevronRightIcon } from '@/components/ui/ArchivalIcons';
import { getRarityTheme } from '@/lib/rarity';
import { EASE_FOLIO } from '@/lib/motion';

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
    const count = rowIdx % 2 === 1 && species.length - cursor >= baseCols - 1 ? baseCols - 1 : baseCols;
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
      const size = Math.round(minSlotSize + (maxSlotSize - minSlotSize) * Math.min(1, Math.max(0, ratio)));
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
  const [posterData, setPosterData] = useState<PosterData | null>(null);
  const [posterList, setPosterList] = useState<PosterListItem[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isGenerating, setIsGenerating] = useState(false);
  const canvasRef = useRef<HTMLDivElement>(null);
  const [canvasWidth, setCanvasWidth] = useState(340);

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

  const fetchPosterData = useCallback(async (id: string) => {
    try {
      const response = await api.get(endpoints.poster.data(id));
      setPosterData(response.data);
    } catch (error) {
      console.error('Failed to fetch poster data:', error);
    }
  }, []);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    const fetchPosters = async () => {
      try {
        const response = await api.get(endpoints.poster.list);
        setPosterList(response.data);
        const index = response.data.findIndex((p: PosterListItem) => p.id === posterId);
        if (index >= 0) setCurrentIndex(index);
      } catch (error) {
        console.error('Failed to fetch poster list:', error);
      }
    };

    fetchPosters();
    if (posterId) fetchPosterData(posterId);
  }, [authState.isLoading, authState.userToken, posterId, router, fetchPosterData]);

  const navigateToPoster = (index: number) => {
    if (index >= 0 && index < posterList.length) {
      const newId = posterList[index].id;
      router.replace(`/poster/detail?id=${newId}`);
      setCurrentIndex(index);
      fetchPosterData(newId);
    }
  };

  const generateMissingIllustration = async () => {
    if (!posterData || isGenerating) return;

    const missingSpecies = posterData.species.find((s) => s.id && !s.has_illustration);
    if (!missingSpecies || !missingSpecies.id) return;

    setIsGenerating(true);
    try {
      await api.post(endpoints.species.generateIllustration(missingSpecies.id));
      await api.post(endpoints.species.generateTransparentIllustration(missingSpecies.id));
      await fetchPosterData(posterData.poster_id);
    } catch (error) {
      console.error('Failed to generate illustration:', error);
    }
    setIsGenerating(false);
  };

  useEffect(() => {
    if (posterData) {
      const hasMissing = posterData.species.some((s) => s.id && !s.has_illustration);
      if (hasMissing && !isGenerating) {
        generateMissingIllustration();
      }
    }
  }, [posterData]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSpeciesClick = (species: PosterSpecies) => {
    if (species.is_seen && species.id) {
      router.push(`/species/detail?id=${species.id}`);
    }
  };

  const { placed, height: canvasHeight, captionWidth } = useMemo(
    () => layoutPosterSpecimens(posterData?.species || [], canvasWidth),
    [posterData?.species, canvasWidth]
  );

  if (authState.isLoading || !authState.userToken) return null;

  const getImageUrl = (url: string | null) => {
    if (!url) return null;
    if (url.startsWith('http://localhost:8000/')) {
      return url.replace('http://localhost:8000/', API_URL);
    }
    if (url.startsWith('http://localhost/')) {
      return url.replace('http://localhost/', API_URL);
    }
    if (url.startsWith('/media/')) {
      return API_URL + url.slice(1);
    }
    return url;
  };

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
        title="Field guide"
        rightSlot={
          posterList.length > 1 ? (
            <div className="flex items-center gap-0.5">
              <button
                type="button"
                onClick={() => navigateToPoster(currentIndex - 1)}
                disabled={currentIndex <= 0}
                aria-label="Previous field guide"
                className="p-1.5 text-ink/80 hover:text-oxblood disabled:opacity-30 transition-colors"
              >
                <ChevronLeftIcon size={18} />
              </button>
              <button
                type="button"
                onClick={() => navigateToPoster(currentIndex + 1)}
                disabled={currentIndex >= posterList.length - 1}
                aria-label="Next field guide"
                className="p-1.5 text-ink/80 hover:text-oxblood disabled:opacity-30 transition-colors"
              >
                <ChevronRightIcon size={18} />
              </button>
            </div>
          ) : undefined
        }
      />

      <div className="max-w-xl mx-auto px-3 pt-3.5">
        {posterData ? (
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
                  {posterData.level}
                </p>
              )}

              <RuleDivider className="my-2.5" width="sm" />

              <p className="text-sm font-garamond italic text-ink-soft tabular-nums">
                {posterData.seen_count} of {posterData.total_count} observed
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

            {isGenerating && (
              <p className="text-center mb-2 text-xs font-garamond italic text-ink-muted">
                Sketching remaining illustrations...
              </p>
            )}

            {/* Scattered vintage naturalist poster field — proportional transparent illustrations & silhouettes */}
            <div
              ref={canvasRef}
              className="relative w-full mx-auto"
              style={{ height: canvasHeight }}
            >
              {placed.map(({ species, x, y, size, index }) => {
                const imgUrl = getImageUrl(species.illustration_url);
                const rarity = getRarityTheme(species.rarity);

                return (
                  <div
                    key={species.id ?? index}
                    className={`absolute ${species.is_seen ? 'z-10 hover:z-20' : 'z-0'}`}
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
                      whileHover={species.is_seen ? { scale: 1.09, y: -3 } : undefined}
                      onClick={() => handleSpeciesClick(species)}
                      title={
                        species.is_seen
                          ? `${species.name}${species.scientific_name ? ` (${species.scientific_name})` : ''}`
                          : 'Unobserved species'
                      }
                      className={`flex flex-col items-center select-none ${
                        species.is_seen ? 'cursor-pointer' : ''
                      }`}
                    >
                      <div
                        className="relative flex items-center justify-center"
                        style={{ width: size, height: size }}
                      >
                        {imgUrl ? (
                          <Image
                            src={imgUrl}
                            alt={species.is_seen ? species.name : 'Unobserved species'}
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
                    </motion.div>
                  </div>
                );
              })}
            </div>

            {/* Quiet poster footer */}
            <footer className="mt-3 pt-2.5 border-t border-ink/12 flex items-center justify-between text-[11px] font-garamond italic text-ink-muted px-1">
              <span>{posterData.poster_name}</span>
              <span className="tabular-nums">
                {posterData.seen_count} / {posterData.total_count} species
              </span>
            </footer>
          </motion.div>
        ) : (
          <div className="flex justify-center py-24">
            <LoadingSpinner label="Opening field guide..." />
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
