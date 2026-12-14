'use client';

import { useEffect, useState, useRef, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import dynamic from 'next/dynamic';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { api, endpoints, API_URL } from '@/lib/api';
import {
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_CROSS_ORIGIN,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_REFERRER_POLICY,
  MAP_TILE_SUBDOMAINS,
  MAP_TILE_URL,
} from '@/lib/map';
import { useSettings } from '@/contexts/SettingsContext';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import RarityBadge from '@/components/ui/RarityBadge';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { CloseIcon, FeatherIcon, MapPinIcon, PauseIcon, PlayIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, modalBackdrop, plateReveal, SPRING_TACTILE } from '@/lib/motion';

const MapContainer = dynamic(
  () => import('react-leaflet').then((mod) => mod.MapContainer),
  { ssr: false }
);
const TileLayer = dynamic(
  () => import('react-leaflet').then((mod) => mod.TileLayer),
  { ssr: false }
);
const Marker = dynamic(
  () => import('react-leaflet').then((mod) => mod.Marker),
  { ssr: false }
);

interface Observation {
  id: number;
  image: string;
  datetime: string;
  location: { latitude: number; longitude: number } | null;
  rarity?: string;
  rarity_reason?: string;
}

interface SpeciesDetails {
  id: number;
  type: string;
  display_name: string;
  scientificNameWithoutAuthor: string;
  illustration_url: string;
  illustration_transparent: string | null;
  has_user_illustration?: boolean;
  user_illustration_observation_id?: number | null;
  rarity: string;
  rarity_reason?: string;
  descriptions: string[];
  audio_description: string | null;
}

function SpeciesDetailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { settings } = useSettings();
  const [speciesDetails, setSpeciesDetails] = useState<SpeciesDetails | null>(null);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [hasLoadedData, setHasLoadedData] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isGeneratingSketch, setIsGeneratingSketch] = useState(false);
  const [sketchingObservationId, setSketchingObservationId] = useState<number | null>(null);
  const [sketchError, setSketchError] = useState<string | null>(null);
  const [hasTriedGenerating, setHasTriedGenerating] = useState(false);
  const [isGeneratingAudio, setIsGeneratingAudio] = useState(false);
  const [hasTriedGeneratingAudio, setHasTriedGeneratingAudio] = useState(false);
  const audioRef = useRef<HTMLAudioElement>(null);
  const hasAutoPlayed = useRef(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [leafletLoaded, setLeafletLoaded] = useState(false);
  const [previewImage, setPreviewImage] = useState<string | null>(null);
  const [mapModal, setMapModal] = useState<{ lat: number; lng: number } | null>(null);

  const speciesId = Number(searchParams.get('id') || 0);
  const fromObservation = searchParams.get('fromObservation') === 'true';

  const handleBack = () => {
    if (fromObservation) {
      router.replace('/home');
    } else {
      router.back();
    }
  };

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (!speciesId) return;

    const fetchData = async () => {
      try {
        const [detailsRes, obsRes] = await Promise.all([
          api.get(endpoints.species.detail(speciesId)),
          api.get(endpoints.species.observations(speciesId)),
        ]);
        setSpeciesDetails(detailsRes.data);
        setObservations(obsRes.data);
        setHasLoadedData(true);
      } catch (error) {
        console.error('Failed to fetch species details:', error);
      }
    };

    fetchData();

    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
    link.onload = () => setLeafletLoaded(true);
    document.head.appendChild(link);

    return () => {
      if (document.head.contains(link)) {
        document.head.removeChild(link);
      }
    };
  }, [authState.isLoading, authState.userToken, speciesId, router]);

  useEffect(() => {
    if (!speciesDetails || !hasLoadedData || hasTriedGenerating) return;

    const shouldGenerateDescriptions = speciesDetails.descriptions && speciesDetails.descriptions.length === 0;
    const shouldGenerateUserSketch = observations.length > 0 && !speciesDetails.has_user_illustration;
    const shouldGenerateSharedIllustration =
      observations.length === 0 && !speciesDetails.illustration_transparent && !speciesDetails.illustration_url;

    if (shouldGenerateDescriptions || shouldGenerateUserSketch || shouldGenerateSharedIllustration) {
      setHasTriedGenerating(true);
      if (shouldGenerateDescriptions || shouldGenerateSharedIllustration) {
        generateContent(shouldGenerateDescriptions, shouldGenerateSharedIllustration);
      }
      if (shouldGenerateUserSketch) {
        generateUserSketch();
      }
    }
  }, [speciesDetails, observations, hasLoadedData, hasTriedGenerating]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!speciesDetails || hasTriedGeneratingAudio) return;
    if (speciesDetails.audio_description) return;
    if (isGenerating || isGeneratingAudio) return;

    setHasTriedGeneratingAudio(true);
    generateAudioDescription();
  }, [speciesDetails, isGenerating, isGeneratingAudio, hasTriedGeneratingAudio]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!settings.autoPlayAudio) return;
    if (!speciesDetails?.audio_description) return;
    if (hasAutoPlayed.current) return;
    if (!audioRef.current) return;

    hasAutoPlayed.current = true;
    audioRef.current.play().then(() => {
      setIsPlaying(true);
    }).catch(() => {
      // Browser may block autoplay; user can press play manually
    });
  }, [speciesDetails?.audio_description, settings.autoPlayAudio]);

  const generateAudioDescription = async () => {
    setIsGeneratingAudio(true);
    try {
      const response = await api.post(endpoints.species.generateAudioDescription(speciesId));
      setSpeciesDetails((prev) =>
        prev
          ? { ...prev, audio_description: response.data.audio_description ?? prev.audio_description }
          : response.data
      );
    } catch (error) {
      console.error('Failed to generate audio description:', error);
    } finally {
      setIsGeneratingAudio(false);
    }
  };

  const generateUserSketch = async (observationId?: number, force = false) => {
    setIsGeneratingSketch(true);
    setSketchError(null);
    if (observationId !== undefined) {
      setSketchingObservationId(observationId);
    }
    try {
      const payload: { observation_id?: number; force?: boolean } = {};
      if (observationId !== undefined) payload.observation_id = observationId;
      if (force) payload.force = true;

      const response = await api.post(
        endpoints.species.generateUserIllustration(speciesId),
        payload,
        { timeout: 60000 }
      );
      setSpeciesDetails((prev) =>
        prev
          ? {
              ...prev,
              illustration_url: response.data.illustration_url,
              has_user_illustration: response.data.has_user_illustration,
              user_illustration_observation_id: response.data.user_illustration_observation_id,
            }
          : response.data
      );
      if (observationId !== undefined) {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    } catch (error) {
      console.error('Failed to generate personal sketch:', error);
      if (observationId !== undefined) {
        setSketchError('Could not sketch from this photo right now. Please try again shortly.');
      }
    } finally {
      setIsGeneratingSketch(false);
      setSketchingObservationId(null);
    }
  };

  const generateContent = async (generateDescriptions: boolean, generateIllustration: boolean) => {
    setIsGenerating(true);
    try {
      const promises: Promise<unknown>[] = [];
      if (generateDescriptions) {
        promises.push(
          api.post(endpoints.species.generateDescriptions(speciesId)).then((res) => {
            setSpeciesDetails((prev) =>
              prev ? { ...prev, descriptions: res.data.descriptions ?? prev.descriptions } : res.data
            );
          })
        );
      }
      if (generateIllustration) {
        promises.push(
          api.post(endpoints.species.generateIllustration(speciesId), {}, { timeout: 60000 }).then((res) => {
            setSpeciesDetails((prev) =>
              prev
                ? {
                    ...prev,
                    illustration_url: prev.has_user_illustration
                      ? prev.illustration_url
                      : res.data.illustration_url,
                    illustration_transparent:
                      res.data.illustration_transparent ?? prev.illustration_transparent,
                  }
                : res.data
            );
          })
        );
      }

      await Promise.all(promises);
    } catch (error) {
      console.error('Failed to generate content:', error);
    } finally {
      setIsGenerating(false);
    }
  };

  const handlePlayPause = async () => {
    if (!audioRef.current) return;
    if (isPlaying) {
      audioRef.current.pause();
    } else {
      try {
        await audioRef.current.play();
      } catch (err) {
        console.error('Audio playback failed:', err);
        setIsPlaying(false);
      }
    }
  };

  const getImageUrl = (url: string) => {
    if (!url) return '';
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

  const formatObservationDate = (datetime: string) => {
    const dateObj = new Date(datetime);
    dateObj.setFullYear(dateObj.getFullYear() - 200);
    return dateObj.toLocaleDateString('en-us', {
      weekday: 'long',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  };

  if (authState.isLoading || !authState.userToken) return null;

  const unlockedDescriptions = speciesDetails?.descriptions?.slice(0, observations.length) || [];
  const nextLockedDescription =
    speciesDetails?.descriptions && speciesDetails.descriptions.length > observations.length
      ? speciesDetails.descriptions[observations.length]
      : null;
  const remainingCount =
    speciesDetails?.descriptions && speciesDetails.descriptions.length > observations.length
      ? speciesDetails.descriptions.length - observations.length
      : 0;

  return (
    <div className="page-background min-h-screen pb-16">
      <TopBar
        onBack={handleBack}
        title={
          speciesDetails?.type === 'bird'
            ? 'Ornithology'
            : speciesDetails?.type === 'plant'
              ? 'Botany'
              : speciesDetails?.type === 'insect'
                ? 'Entomology'
                : undefined
        }
      />

      {speciesDetails ? (
        <article className="max-w-lg mx-auto px-5 pt-4">
          {/* Specimen illustration printed directly on rag paper with copperplate registration marks */}
          <motion.div
            variants={plateReveal}
            initial="hidden"
            animate="visible"
            className="relative mb-5 px-3 py-4"
          >
            {/* Subtle copperplate corner marks */}
            <span className="pointer-events-none absolute top-0 left-0 w-3.5 h-3.5 border-t border-l border-ink/25" aria-hidden="true" />
            <span className="pointer-events-none absolute top-0 right-0 w-3.5 h-3.5 border-t border-r border-ink/25" aria-hidden="true" />
            <span className="pointer-events-none absolute bottom-0 left-0 w-3.5 h-3.5 border-b border-l border-ink/25" aria-hidden="true" />
            <span className="pointer-events-none absolute bottom-0 right-0 w-3.5 h-3.5 border-b border-r border-ink/25" aria-hidden="true" />

            {speciesDetails.illustration_url ? (
              <div className="w-full aspect-[4/3] max-h-[330px] relative">
                <Image
                  key={speciesDetails.illustration_url}
                  src={getImageUrl(speciesDetails.illustration_url)}
                  alt={speciesDetails.display_name}
                  fill
                  className={`object-contain drop-shadow-[0_10px_18px_rgba(36,25,17,0.14)] transition-opacity duration-500 ${
                    isGeneratingSketch ? 'opacity-50' : 'opacity-100'
                  }`}
                  priority
                />
                {isGeneratingSketch && (
                  <div className="absolute inset-0 flex items-end justify-center pb-2 pointer-events-none">
                    <span className="inline-flex items-center gap-2 px-3 py-1 rounded-[3px] bg-vellum-tint/92 border border-ink/20 shadow-sm text-xs font-garamond italic text-ink">
                      <span className="w-3 h-3 rounded-full border border-oxblood border-t-transparent animate-spin" />
                      Sketching from your observation...
                    </span>
                  </div>
                )}
              </div>
            ) : isGenerating || isGeneratingSketch ? (
              <div className="w-full aspect-[4/3] flex flex-col items-center justify-center">
                <LoadingSpinner
                  label={
                    isGeneratingSketch
                      ? 'Sketching from your observation...'
                      : 'Sketching the specimen...'
                  }
                />
              </div>
            ) : null}

            {speciesDetails.has_user_illustration && !isGeneratingSketch && (
              <p className="mt-2 text-center text-xs font-garamond italic text-ink-muted flex items-center justify-center gap-1.5">
                <FeatherIcon size={12} className="text-oxblood/70" />
                <span>Sketched from your field observation</span>
              </p>
            )}

            {sketchError && (
              <p className="mt-2 text-center text-xs font-garamond italic text-madder">
                {sketchError}
              </p>
            )}
          </motion.div>

          {/* Classical plate caption block */}
          <motion.header
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.08, ease: EASE_FOLIO }}
            className="text-center"
          >
            <h1 className="text-[30px] font-old-standard text-ink leading-[1.15]">
              {speciesDetails.display_name}
            </h1>
            <p className="font-garamond italic text-[19px] text-ink-soft mt-1 mb-3.5">
              {speciesDetails.scientificNameWithoutAuthor}
            </p>
            <div className="flex items-center justify-center gap-3 flex-wrap">
              <RarityBadge rarity={speciesDetails.rarity} />

              {isGeneratingAudio ? (
                <span className="inline-flex items-center gap-2 px-3 py-0.5 rounded-[3px] border border-ink/15 text-xs font-garamond italic text-ink-muted">
                  <span className="w-3 h-3 rounded-full border border-oxblood border-t-transparent animate-spin" />
                  Preparing audio...
                </span>
              ) : speciesDetails.audio_description ? (
                <>
                  <motion.button
                    whileHover={{ scale: 1.03 }}
                    whileTap={{ scale: 0.96 }}
                    transition={SPRING_TACTILE}
                    onClick={handlePlayPause}
                    aria-label={isPlaying ? 'Pause audio description' : 'Play audio description'}
                    className={`inline-flex items-center gap-2 px-3.5 py-0.5 rounded-[3px] border text-[15px] font-garamond transition-colors ${
                      isPlaying
                        ? 'bg-oxblood text-vellum-tint border-oxblood-dark'
                        : 'bg-vellum-tint/70 text-ink border-ink/28 hover:border-oxblood hover:text-oxblood'
                    }`}
                  >
                    {isPlaying ? <PauseIcon size={12} /> : <PlayIcon size={12} />}
                    <span>{isPlaying ? 'Pause' : 'Listen'}</span>
                    {isPlaying && (
                      <span className="flex items-end gap-[2px] h-3 ml-0.5" aria-hidden="true">
                        <span className="w-[2px] h-full bg-current rounded-full audio-wave-bar" style={{ animationDelay: '0ms' }} />
                        <span className="w-[2px] h-full bg-current rounded-full audio-wave-bar" style={{ animationDelay: '180ms' }} />
                        <span className="w-[2px] h-full bg-current rounded-full audio-wave-bar" style={{ animationDelay: '340ms' }} />
                      </span>
                    )}
                  </motion.button>
                  <audio
                    ref={audioRef}
                    src={getImageUrl(speciesDetails.audio_description)}
                    onPlay={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                    onEnded={() => setIsPlaying(false)}
                  />
                </>
              ) : null}
            </div>
            {speciesDetails.rarity_reason && (
              <p className="mt-3 max-w-md mx-auto font-garamond italic text-[15px] leading-snug text-ink-muted">
                {speciesDetails.rarity_reason}
              </p>
            )}
          </motion.header>

          <RuleDivider className="my-6" width="md" />

          {/* Field journal prose with authentic drop cap */}
          <motion.section
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.14, ease: EASE_FOLIO }}
            className="space-y-4 px-1"
          >
            {unlockedDescriptions.map((desc, index) => (
              <p
                key={index}
                className={`font-garamond text-[19px] leading-[1.7] text-ink/90 ${
                  index === 0 ? 'drop-cap' : ''
                }`}
              >
                {desc.replace(
                  '[DATE]',
                  observations[0] ? `On ${formatObservationDate(observations[0].datetime)}` : ''
                )}
              </p>
            ))}

            {isGenerating && unlockedDescriptions.length === 0 && (
              <p className="font-garamond italic text-center text-ink-muted py-4">
                Writing notes on this specimen...
              </p>
            )}

            {/* Locked paragraph teaser */}
            {remainingCount > 0 && (
              <div className="relative mt-5 py-3">
                {nextLockedDescription && (
                  <p
                    className="font-garamond text-[18px] leading-relaxed text-ink/35 select-none blur-[4.5px] pointer-events-none line-clamp-3"
                    aria-hidden="true"
                  >
                    {nextLockedDescription}
                  </p>
                )}
                <div className={`${nextLockedDescription ? 'absolute inset-0' : ''} flex items-center justify-center`}>
                  <span className="folio-double-frame px-4 py-1.5 font-garamond italic text-sm text-ink">
                    <strong className="not-italic font-semibold text-oxblood">{remainingCount}</strong> more{' '}
                    {remainingCount === 1 ? 'observation' : 'observations'} to unlock further notes
                  </span>
                </div>
              </div>
            )}
          </motion.section>

          {/* Observations — tipped-in photographic plates */}
          {observations.length > 0 && (
            <motion.section
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.42, delay: 0.2, ease: EASE_FOLIO }}
              className="mt-9"
            >
              <div className="flex items-center gap-3 mb-5">
                <span className="flex-1 h-px bg-ink/18" />
                <h2 className="font-old-standard text-xs tracking-[0.22em] uppercase text-ink-soft">
                  Field observations
                </h2>
                <span className="flex-1 h-px bg-ink/18" />
              </div>

              <div className="space-y-6">
                {observations.map((obs) => (
                  <figure key={obs.id} className="border-b border-ink/12 pb-5 last:border-b-0">
                    <div
                      className={`grid gap-3 ${
                        obs.location && obs.location.latitude != null && obs.location.longitude != null && leafletLoaded
                          ? 'grid-cols-2'
                          : 'grid-cols-1'
                      }`}
                    >
                      <button
                        type="button"
                        className="aspect-square relative bg-vellum-tint p-1.5 border border-ink/20 shadow-[0_3px_10px_-3px_rgba(36,25,17,0.2)] cursor-pointer group"
                        onClick={() => setPreviewImage(getImageUrl(obs.image))}
                        aria-label="Inspect observation photo"
                      >
                        <div className="relative w-full h-full overflow-hidden">
                          <Image
                            src={getImageUrl(obs.image)}
                            alt="Observation"
                            fill
                            className="object-cover transition-transform duration-300 group-hover:scale-105"
                          />
                        </div>
                      </button>

                      {obs.location && obs.location.latitude != null && obs.location.longitude != null && leafletLoaded && (
                        <button
                          type="button"
                          className="aspect-square bg-vellum-tint p-1.5 border border-ink/20 shadow-[0_3px_10px_-3px_rgba(36,25,17,0.2)] cursor-pointer relative z-0 text-left"
                          onClick={() => setMapModal({ lat: obs.location!.latitude, lng: obs.location!.longitude })}
                          aria-label="Open observation location on map"
                        >
                          <div className="relative w-full h-full overflow-hidden">
                            <MapContainer
                              center={[obs.location.latitude, obs.location.longitude]}
                              zoom={13}
                              scrollWheelZoom={false}
                              dragging={false}
                              zoomControl={false}
                              attributionControl={false}
                              className="h-full w-full pointer-events-none"
                            >
                              <TileLayer
                                className="archival-map-tiles"
                                attribution={MAP_TILE_ATTRIBUTION}
                                url={MAP_TILE_URL}
                                subdomains={MAP_TILE_SUBDOMAINS}
                                maxZoom={MAP_TILE_MAX_ZOOM}
                                crossOrigin={MAP_TILE_CROSS_ORIGIN}
                                referrerPolicy={MAP_TILE_REFERRER_POLICY}
                              />
                              <Marker position={[obs.location.latitude, obs.location.longitude]} />
                            </MapContainer>
                            <span className="absolute bottom-1.5 right-1.5 z-[400] bg-vellum-tint/90 border border-ink/25 rounded-[2px] p-1 text-ink">
                              <MapPinIcon size={12} />
                            </span>
                          </div>
                        </button>
                      )}
                    </div>

                    <figcaption className="text-sm font-garamond italic text-center mt-2.5 text-ink-muted">
                      <span>Recorded {formatObservationDate(obs.datetime)}</span>
                      {observations.length > 1 && obs.rarity && new Set(observations.map((o) => o.rarity).filter(Boolean)).size > 1 && (
                        <span className="ml-2 not-italic inline-block align-middle">
                          <RarityBadge rarity={obs.rarity} size="sm" />
                        </span>
                      )}
                    </figcaption>

                    <div className="mt-2 flex items-center justify-center gap-2">
                      {speciesDetails.user_illustration_observation_id === obs.id ? (
                        <>
                          <span className="inline-flex items-center gap-1 text-xs font-garamond italic text-verdigris">
                            <FeatherIcon size={12} />
                            <span>Current plate sketch</span>
                          </span>
                          <span className="text-ink/25" aria-hidden="true">·</span>
                          <button
                            type="button"
                            onClick={() => generateUserSketch(obs.id, true)}
                            disabled={isGeneratingSketch}
                            className="inline-flex items-center gap-1.5 text-xs font-garamond text-oxblood hover:underline underline-offset-2 disabled:opacity-45 transition-opacity"
                          >
                            {sketchingObservationId === obs.id ? (
                              <>
                                <span className="w-2.5 h-2.5 rounded-full border border-oxblood border-t-transparent animate-spin" />
                                <span>Sketching...</span>
                              </>
                            ) : (
                              <span>Re-sketch</span>
                            )}
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => generateUserSketch(obs.id, true)}
                          disabled={isGeneratingSketch}
                          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-[3px] border border-ink/22 bg-vellum-tint/70 text-xs font-garamond text-ink hover:border-oxblood hover:text-oxblood disabled:opacity-45 transition-colors"
                        >
                          {sketchingObservationId === obs.id ? (
                            <>
                              <span className="w-2.5 h-2.5 rounded-full border border-oxblood border-t-transparent animate-spin" />
                              <span>Sketching...</span>
                            </>
                          ) : (
                            <>
                              <FeatherIcon size={12} />
                              <span>Sketch from this photo</span>
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  </figure>
                ))}
              </div>
            </motion.section>
          )}
        </article>
      ) : (
        <div className="flex justify-center py-28">
          <LoadingSpinner label="Opening specimen sheet..." />
        </div>
      )}

      {/* Full-size photo lightbox */}
      <AnimatePresence>
        {previewImage && (
          <motion.div
            variants={modalBackdrop}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="fixed inset-0 z-[1000] bg-ink/90 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setPreviewImage(null)}
          >
            <button
              aria-label="Close image preview"
              className="absolute top-4 right-4 w-10 h-10 rounded-full bg-vellum/15 hover:bg-vellum/25 text-vellum-tint flex items-center justify-center z-10 transition-colors"
              onClick={() => setPreviewImage(null)}
            >
              <CloseIcon size={20} />
            </button>
            <motion.div
              initial={{ scale: 0.94, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.96, opacity: 0 }}
              transition={{ duration: 0.25, ease: EASE_FOLIO }}
              className="relative w-full h-full max-w-4xl max-h-[86vh]"
            >
              <Image
                src={previewImage}
                alt="Full size observation"
                fill
                className="object-contain"
              />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Full-size map modal */}
      <AnimatePresence>
        {mapModal && leafletLoaded && (
          <motion.div
            variants={modalBackdrop}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="fixed inset-0 z-[1000] bg-ink/85 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setMapModal(null)}
          >
            <button
              aria-label="Close map"
              className="absolute top-4 right-4 w-10 h-10 rounded-full bg-vellum/20 hover:bg-vellum/30 text-vellum-tint flex items-center justify-center z-10 transition-colors"
              onClick={(e) => {
                e.stopPropagation();
                setMapModal(null);
              }}
            >
              <CloseIcon size={20} />
            </button>
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.96, opacity: 0 }}
              transition={{ duration: 0.25, ease: EASE_FOLIO }}
              className="w-[92vw] max-w-2xl h-[75vh] rounded-[4px] overflow-hidden border-2 border-vellum/30 shadow-folio-lg"
              onClick={(e) => e.stopPropagation()}
            >
              <MapContainer
                center={[mapModal.lat, mapModal.lng]}
                zoom={15}
                scrollWheelZoom={true}
                dragging={true}
                zoomControl={true}
                attributionControl={true}
                className="h-full w-full"
              >
                <TileLayer
                  className="archival-map-tiles"
                  attribution={MAP_TILE_ATTRIBUTION}
                  url={MAP_TILE_URL}
                  subdomains={MAP_TILE_SUBDOMAINS}
                  maxZoom={MAP_TILE_MAX_ZOOM}
                  crossOrigin={MAP_TILE_CROSS_ORIGIN}
                  referrerPolicy={MAP_TILE_REFERRER_POLICY}
                />
                <Marker position={[mapModal.lat, mapModal.lng]} />
              </MapContainer>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function SpeciesDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="page-background min-h-screen flex items-center justify-center">
          <LoadingSpinner />
        </div>
      }
    >
      <SpeciesDetailContent />
    </Suspense>
  );
}
