'use client';

import { useEffect, useState, Suspense, useMemo } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { api, endpoints, API_URL } from '@/lib/api';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { getRarityTheme } from '@/lib/rarity';
import { folioContainer, folioItem, EASE_FOLIO, SPRING_TACTILE } from '@/lib/motion';

interface Species {
  id: number;
  display_name: string;
  illustration_url: string;
  rarity: string;
}

const RARITY_ORDER = ['Very Common', 'Common', 'Uncommon', 'Rare', 'Legendary'];

function SpeciesListContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const urlRarity = searchParams.get('rarity') || 'all';
  const [speciesList, setSpeciesList] = useState<Species[] | null>(null);
  const [rarityFilter, setRarityFilter] = useState<string>(urlRarity);
  const [brokenImages, setBrokenImages] = useState<Record<number, boolean>>({});
  const [mounted, setMounted] = useState(false);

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
  const collectionTitle =
    type === 'bird' ? 'Ornithology' : type === 'insect' ? 'Entomology' : 'Botany';
  const disciplineImage =
    type === 'bird'
      ? '/images/ornithology.png'
      : type === 'insect'
        ? '/images/entomology.png'
        : '/images/botany.png';
  const specimenNoun = type === 'bird' ? 'bird' : type === 'insect' ? 'insect' : 'plant';

  useEffect(() => {
    setMounted(true);
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    const fetchSpeciesList = async () => {
      try {
        const response = await api.get(endpoints.species.list(type));
        setSpeciesList(response.data);
      } catch (error) {
        console.error('Failed to fetch species list:', error);
        setSpeciesList([]);
      }
    };

    fetchSpeciesList();
  }, [authState.isLoading, authState.userToken, type]); // eslint-disable-line react-hooks/exhaustive-deps

  const availableRarities = useMemo(() => {
    if (!speciesList) return [];
    const present = new Set(speciesList.map((s) => (s.rarity === 'Very Common' ? 'Common' : s.rarity)));
    return RARITY_ORDER.filter((r) => r !== 'Very Common' && present.has(r));
  }, [speciesList]);

  const effectiveRarityFilter =
    speciesList !== null && rarityFilter !== 'all' && !availableRarities.includes(rarityFilter)
      ? 'all'
      : rarityFilter;

  const filteredSpecies = useMemo(() => {
    if (!speciesList) return [];
    if (effectiveRarityFilter === 'all') return speciesList;
    return speciesList.filter((s) => {
      const normalized = s.rarity === 'Very Common' ? 'Common' : s.rarity;
      return normalized === effectiveRarityFilter;
    });
  }, [speciesList, effectiveRarityFilter]);

  if (!mounted || authState.isLoading || !authState.userToken) return null;

  const getImageUrl = (url: string) => {
    if (!url) return '/images/placeholder.png';
    return url.replace('http://localhost/', API_URL);
  };

  return (
    <div className="page-background min-h-screen pb-14">
      <TopBar onBack={() => router.back()} />

      <div className="max-w-2xl mx-auto px-4 pt-4">
        <motion.header
          initial={{ opacity: 0, y: 6 }}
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
              {effectiveRarityFilter === 'all'
                ? speciesList.length === 1
                  ? '1 species recorded'
                  : `${speciesList.length} species recorded`
                : `${filteredSpecies.length} ${getRarityTheme(effectiveRarityFilter).label.toLowerCase()} species recorded`}
            </p>
          )}
        </motion.header>

        {/* Minimalist book-index rarity filter */}
        {speciesList && availableRarities.length > 1 && (
          <div className="border-b border-ink/15 mb-5 overflow-x-auto overflow-y-hidden no-scrollbar">
            <div className="flex items-center justify-center gap-4 min-w-max mx-auto px-1">
              {[{ key: 'all', label: 'All' }, ...availableRarities.map((r) => ({ key: r, label: getRarityTheme(r).label }))].map((tab) => {
                const active = effectiveRarityFilter === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => handleRarityFilterChange(tab.key)}
                    className={`relative pb-2.5 text-sm font-garamond transition-colors whitespace-nowrap ${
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

        {speciesList === null ? (
          <div className="flex justify-center py-20">
            <LoadingSpinner label="Loading collection..." />
          </div>
        ) : speciesList.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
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
              Nothing recorded yet
            </p>
            <p className="text-base font-garamond italic text-ink-soft mb-6">
              Head outside and photograph a{specimenNoun === 'insect' ? 'n' : ''} {specimenNoun} to begin your collection.
            </p>
            <Link href="/camera" className="btn-primary text-base py-2.5 px-6">
              Make an observation
            </Link>
          </motion.div>
        ) : (
          /* Specimens printed directly onto rag paper without grid borders */
          <motion.div
            key={effectiveRarityFilter}
            variants={folioContainer}
            initial="hidden"
            animate="visible"
            className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-6"
          >
            {filteredSpecies.map((species) => {
              const rarity = getRarityTheme(species.rarity);
              return (
                <motion.div key={species.id} variants={folioItem}>
                  <Link
                    href={`/species/detail?id=${species.id}`}
                    className="group relative flex flex-col items-center px-2 py-2 h-full rounded transition-colors duration-200 hover:bg-ink/[0.03]"
                  >
                    <div className="w-full aspect-square max-w-[152px] relative mb-1 flex items-center justify-center">
                      {species.illustration_url && !brokenImages[species.id] ? (
                        <Image
                          src={getImageUrl(species.illustration_url)}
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
          </motion.div>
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
