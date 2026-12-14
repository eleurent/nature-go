'use client';

import { useEffect, useState, useRef, useMemo, useCallback, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import dynamic from 'next/dynamic';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useSettings } from '@/contexts/SettingsContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import {
  getCachedMediaObjectUrl,
  getCachedSpeciesDetail,
  getCachedSpeciesObservations,
  isNetworkError,
} from '@/lib/offlineCache';
import CorrectSpeciesModal, {
  CorrectSpeciesObservation,
  IdentificationCandidate,
} from '@/components/CorrectSpeciesModal';
import {
  createArchivalMarkerIcon,
  formatCoordinates,
  loadLeaflet,
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_CROSS_ORIGIN,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_REFERRER_POLICY,
  MAP_TILE_SUBDOMAINS,
  MAP_TILE_URL,
  SPECIES_TYPE_TO_COLOR,
} from '@/lib/map';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import RarityBadge from '@/components/ui/RarityBadge';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { CloseIcon, FeatherIcon, MapPinIcon, PauseIcon, PlayIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, modalBackdrop, plateReveal, SPRING_TACTILE } from '@/lib/motion';
import { getDisciplineLabel, getOrganLabel, Language, useT } from '@/lib/i18n';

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
const Popup = dynamic(
  () => import('react-leaflet').then((mod) => mod.Popup),
  { ssr: false }
);

const FitObservationBounds = dynamic(
  () =>
    import('react-leaflet').then((mod) => {
      const { useMap } = mod;
      function FitBoundsInner({ points }: { points: [number, number][] }) {
        const map = useMap();
        useEffect(() => {
          if (points.length === 0) return;
          if (points.length === 1) {
            map.setView(points[0], 13);
          } else {
            map.fitBounds(points, { padding: [28, 28], maxZoom: 14 });
          }
        }, [points, map]);
        return null;
      }
      FitBoundsInner.displayName = 'FitObservationBounds';
      return FitBoundsInner;
    }),
  { ssr: false }
);

interface ObservationExtraPhoto {
  id: number;
  image: string;
  organ?: string;
}

interface Observation {
  id: number;
  image: string;
  type?: string;
  organ?: string;
  species?: number | null;
  datetime: string;
  location: { latitude: number; longitude: number } | null;
  rarity?: string;
  rarity_reason?: string;
  is_vagrant?: boolean;
  extra_photos?: ObservationExtraPhoto[];
  identification_response?: {
    results?: IdentificationCandidate[];
  } | null;
}

function formatOrganBadge(organ: string | undefined, language: Language): string | null {
  if (!organ || organ === 'whole' || organ === 'auto') return null;
  return getOrganLabel(organ, language);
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
  is_vagrant?: boolean;
  descriptions: string[];
  audio_description: string | null;
}

function SpeciesDetailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { settings } = useSettings();
  const { profileMethods } = useUserProfile();
  const isOnline = useOnlineStatus();
  const { t, language, formatArchivalDate } = useT();

  const [speciesDetails, setSpeciesDetails] = useState<SpeciesDetails | null>(null);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [hasLoadedData, setHasLoadedData] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isOfflineCopy, setIsOfflineCopy] = useState(false);
  const [cachedIllustrationUrl, setCachedIllustrationUrl] = useState<string | null>(null);
  const [cachedAudioUrl, setCachedAudioUrl] = useState<string | null>(null);
  const cachedMediaObjectUrlsRef = useRef<string[]>([]);

  const [isGenerating, setIsGenerating] = useState(false);
  const [descriptionError, setDescriptionError] = useState<string | null>(null);
  const [isGeneratingSketch, setIsGeneratingSketch] = useState(false);
  const [sketchingObservationId, setSketchingObservationId] = useState<number | null>(null);
  const [sketchError, setSketchError] = useState<string | null>(null);
  const [lastFailedSketchObsId, setLastFailedSketchObsId] = useState<number | undefined>(undefined);
  const [hasTriedGenerating, setHasTriedGenerating] = useState(false);

  const [isGeneratingAudio, setIsGeneratingAudio] = useState(false);
  const [audioError, setAudioError] = useState<string | null>(null);
  const [hasTriedGeneratingAudio, setHasTriedGeneratingAudio] = useState(false);

  const audioRef = useRef<HTMLAudioElement>(null);
  const hasAutoPlayed = useRef(false);
  const activeSpeciesIdRef = useRef<number>(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [leafletModule, setLeafletModule] = useState<typeof import('leaflet') | null>(null);
  const [previewImage, setPreviewImage] = useState<string | null>(null);
  const [mapModal, setMapModal] = useState<{ lat: number; lng: number } | null>(null);

  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [correctingObs, setCorrectingObs] = useState<Observation | null>(null);

  const revokeCachedMediaUrls = useCallback(() => {
    for (const url of cachedMediaObjectUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    cachedMediaObjectUrlsRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      revokeCachedMediaUrls();
    };
  }, [revokeCachedMediaUrls]);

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
    let cancelled = false;
    loadLeaflet().then((L) => {
      if (!cancelled) setLeafletModule(L);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Close lightbox or map modal on Escape key
  useEffect(() => {
    if (!previewImage && !mapModal) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (previewImage) setPreviewImage(null);
        else if (mapModal) setMapModal(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [previewImage, mapModal]);

  const hydrateOfflineMedia = useCallback(
    async (detail: SpeciesDetails, targetId: number, signal?: { cancelled: boolean }) => {
      revokeCachedMediaUrls();
      const created: string[] = [];
      const [illuBlobUrl, audioBlobUrl] = await Promise.all([
        getCachedMediaObjectUrl(detail.illustration_url),
        getCachedMediaObjectUrl(detail.audio_description),
      ]);
      if (illuBlobUrl) created.push(illuBlobUrl);
      if (audioBlobUrl) created.push(audioBlobUrl);

      if (signal?.cancelled || activeSpeciesIdRef.current !== targetId) {
        for (const url of created) URL.revokeObjectURL(url);
        return;
      }
      cachedMediaObjectUrlsRef.current = created;
      setCachedIllustrationUrl(illuBlobUrl);
      setCachedAudioUrl(audioBlobUrl);
    },
    [revokeCachedMediaUrls]
  );

  const fetchSpeciesAndObservations = useCallback(
    async (targetId: number, signal?: { cancelled: boolean }) => {
      setLoadError(null);
      setIsOfflineCopy(false);
      revokeCachedMediaUrls();
      setCachedIllustrationUrl(null);
      setCachedAudioUrl(null);

      const loadFromOfflineCache = async (): Promise<boolean> => {
        const [cachedDetail, cachedObs] = await Promise.all([
          getCachedSpeciesDetail(targetId),
          getCachedSpeciesObservations(targetId),
        ]);
        if (signal?.cancelled || activeSpeciesIdRef.current !== targetId) return true;
        if (cachedDetail) {
          setSpeciesDetails(cachedDetail);
          setObservations(cachedObs ?? []);
          setHasLoadedData(true);
          setIsOfflineCopy(true);
          hydrateOfflineMedia(cachedDetail, targetId, signal);
          return true;
        }
        return false;
      };

      if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        const loaded = await loadFromOfflineCache();
        if (!loaded && !signal?.cancelled && activeSpeciesIdRef.current === targetId) {
          setLoadError(t('speciesDetail.offlineNotSaved'));
        }
        return;
      }

      try {
        const [detailsRes, obsRes] = await Promise.all([
          api.get(endpoints.species.detail(targetId)),
          api.get(endpoints.species.observations(targetId)),
        ]);
        if (signal?.cancelled || activeSpeciesIdRef.current !== targetId) return;
        setSpeciesDetails(detailsRes.data);
        setObservations(obsRes.data);
        setHasLoadedData(true);
        setIsOfflineCopy(false);
      } catch (error) {
        console.error('Failed to fetch species details:', error);
        if (isNetworkError(error)) {
          const loaded = await loadFromOfflineCache();
          if (loaded) return;
        }
        if (signal?.cancelled || activeSpeciesIdRef.current !== targetId) return;
        setLoadError(t('speciesDetail.loadError'));
      }
    },
    [hydrateOfflineMedia, revokeCachedMediaUrls, t]
  );

  // Reset all local state whenever speciesId or language changes, then fetch fresh data
  // (resetting hasTriedGenerating / hasTriedGeneratingAudio so switching language triggers on-the-fly generation)
  useEffect(() => {
    activeSpeciesIdRef.current = speciesId;

    if (audioRef.current) {
      audioRef.current.pause();
    }
    hasAutoPlayed.current = false;
    setIsPlaying(false);
    setSpeciesDetails(null);
    setObservations([]);
    setHasLoadedData(false);
    setLoadError(null);
    setIsOfflineCopy(false);
    revokeCachedMediaUrls();
    setCachedIllustrationUrl(null);
    setCachedAudioUrl(null);
    setIsGenerating(false);
    setDescriptionError(null);
    setIsGeneratingSketch(false);
    setSketchingObservationId(null);
    setSketchError(null);
    setLastFailedSketchObsId(undefined);
    setHasTriedGenerating(false);
    setIsGeneratingAudio(false);
    setAudioError(null);
    setHasTriedGeneratingAudio(false);
    setPreviewImage(null);
    setMapModal(null);
    setConfirmDeleteId(null);
    setDeletingId(null);
    setDeleteError(null);
    setCorrectingObs(null);

    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (!speciesId) return;

    const signal = { cancelled: false };
    fetchSpeciesAndObservations(speciesId, signal);

    return () => {
      signal.cancelled = true;
    };
  }, [
    authState.isLoading,
    authState.userToken,
    speciesId,
    language,
    router,
    fetchSpeciesAndObservations,
    revokeCachedMediaUrls,
  ]);

  const generateAudioDescription = useCallback(async () => {
    const targetId = speciesId;
    setIsGeneratingAudio(true);
    setAudioError(null);
    try {
      const response = await api.post(endpoints.species.generateAudioDescription(targetId));
      if (activeSpeciesIdRef.current !== targetId) return;
      setSpeciesDetails((prev) =>
        prev
          ? {
              ...prev,
              audio_description:
                response.data.audio_description ??
                response.data.audio_description_url ??
                prev.audio_description,
            }
          : response.data
      );
    } catch (error) {
      console.error('Failed to generate audio description:', error);
      if (activeSpeciesIdRef.current === targetId) {
        setAudioError(t('speciesDetail.audioUnavailable'));
      }
    } finally {
      if (activeSpeciesIdRef.current === targetId) {
        setIsGeneratingAudio(false);
      }
    }
  }, [speciesId, t]);

  const generateUserSketch = useCallback(
    async (observationId?: number, force = false) => {
      const targetId = speciesId;
      setIsGeneratingSketch(true);
      setSketchError(null);
      setLastFailedSketchObsId(undefined);
      if (observationId !== undefined) {
        setSketchingObservationId(observationId);
      }
      try {
        const payload: { observation_id?: number; force?: boolean } = {};
        if (observationId !== undefined) payload.observation_id = observationId;
        if (force) payload.force = true;

        const response = await api.post(
          endpoints.species.generateUserIllustration(targetId),
          payload,
          { timeout: 60000 }
        );
        if (activeSpeciesIdRef.current !== targetId) return;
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
        if (activeSpeciesIdRef.current === targetId) {
          setLastFailedSketchObsId(observationId);
          setSketchError(t('speciesDetail.sketchError'));
        }
      } finally {
        if (activeSpeciesIdRef.current === targetId) {
          setIsGeneratingSketch(false);
          setSketchingObservationId(null);
        }
      }
    },
    [speciesId, t]
  );

  const generateContent = useCallback(
    async (generateDescriptions: boolean, generateIllustration: boolean) => {
      const targetId = speciesId;
      setIsGenerating(true);
      if (generateDescriptions) setDescriptionError(null);
      if (generateIllustration) setSketchError(null);
      try {
        const tasks: Promise<void>[] = [];
        if (generateDescriptions) {
          tasks.push(
            api
              .post(endpoints.species.generateDescriptions(targetId))
              .then((res) => {
                if (activeSpeciesIdRef.current !== targetId) return;
                setSpeciesDetails((prev) =>
                  prev
                    ? {
                        ...prev,
                        descriptions: res.data.descriptions ?? prev.descriptions,
                        display_name: res.data.display_name ?? prev.display_name,
                      }
                    : res.data
                );
              })
              .catch((err) => {
                console.error('Failed to generate descriptions:', err);
                if (activeSpeciesIdRef.current === targetId) {
                  setDescriptionError(t('speciesDetail.notesError'));
                }
              })
          );
        }
        if (generateIllustration) {
          tasks.push(
            api
              .post(endpoints.species.generateIllustration(targetId), {}, { timeout: 60000 })
              .then((res) => {
                if (activeSpeciesIdRef.current !== targetId) return;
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
              .catch((err) => {
                console.error('Failed to generate illustration:', err);
                if (activeSpeciesIdRef.current === targetId) {
                  setSketchError(t('speciesDetail.sketchError'));
                }
              })
          );
        }

        await Promise.all(tasks);
      } finally {
        if (activeSpeciesIdRef.current === targetId) {
          setIsGenerating(false);
        }
      }
    },
    [speciesId, t]
  );

  useEffect(() => {
    if (!speciesDetails || !hasLoadedData || hasTriedGenerating || isOfflineCopy || !isOnline) {
      return;
    }

    const shouldGenerateDescriptions =
      Array.isArray(speciesDetails.descriptions) && speciesDetails.descriptions.length === 0;
    const shouldGenerateUserSketch =
      observations.length > 0 && !speciesDetails.has_user_illustration;
    const shouldGenerateSharedIllustration =
      observations.length === 0 &&
      !speciesDetails.illustration_transparent &&
      !speciesDetails.illustration_url;

    if (shouldGenerateDescriptions || shouldGenerateUserSketch || shouldGenerateSharedIllustration) {
      setHasTriedGenerating(true);
      if (shouldGenerateDescriptions || shouldGenerateSharedIllustration) {
        generateContent(shouldGenerateDescriptions, shouldGenerateSharedIllustration);
      }
      if (shouldGenerateUserSketch) {
        generateUserSketch();
      }
    }
  }, [
    speciesDetails,
    observations,
    hasLoadedData,
    hasTriedGenerating,
    isOfflineCopy,
    isOnline,
    generateContent,
    generateUserSketch,
  ]);

  // Fix audio TTS race condition: wait until descriptions are actually populated before requesting TTS
  useEffect(() => {
    if (!speciesDetails || !hasLoadedData || hasTriedGeneratingAudio || isOfflineCopy || !isOnline) {
      return;
    }
    if (speciesDetails.audio_description) return;
    if (!speciesDetails.descriptions || speciesDetails.descriptions.length === 0) return;
    if (isGenerating || isGeneratingAudio) return;

    setHasTriedGeneratingAudio(true);
    generateAudioDescription();
  }, [
    speciesDetails,
    hasLoadedData,
    isGenerating,
    isGeneratingAudio,
    hasTriedGeneratingAudio,
    isOfflineCopy,
    isOnline,
    generateAudioDescription,
  ]);

  useEffect(() => {
    if (!settings.autoPlayAudio) return;
    if (!speciesDetails?.audio_description) return;
    if (hasAutoPlayed.current) return;
    if (!audioRef.current) return;

    hasAutoPlayed.current = true;
    audioRef.current
      .play()
      .then(() => {
        setIsPlaying(true);
      })
      .catch(() => {
        // Browser may block autoplay; user can press play manually
      });
  }, [speciesDetails?.audio_description, settings.autoPlayAudio]);

  const handleDeleteObservation = async (obsId: number) => {
    setDeletingId(obsId);
    setDeleteError(null);
    try {
      await api.delete(endpoints.observations.delete(obsId));
      setConfirmDeleteId(null);
      setObservations((prev) => prev.filter((o) => o.id !== obsId));
      profileMethods.fetchProfile();
      // Refresh species details in case rarity or user sketch changed
      await fetchSpeciesAndObservations(speciesId);
    } catch (error) {
      console.error('Failed to delete observation:', error);
      setDeleteError(t('speciesDetail.deleteError'));
    } finally {
      setDeletingId(null);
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

  const formatObservationDate = (datetime: string) =>
    formatArchivalDate(datetime, {
      weekday: 'long',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });

  // Oldest observation represents the initial discovery date for [DATE] substitution
  const discoveryObservation = useMemo(() => {
    if (observations.length === 0) return null;
    return observations.reduce((oldest, current) =>
      new Date(current.datetime).getTime() < new Date(oldest.datetime).getTime()
        ? current
        : oldest
    );
  }, [observations]);

  const locatedObservations = useMemo(
    () =>
      observations.filter(
        (obs) =>
          obs.location != null &&
          obs.location.latitude != null &&
          obs.location.longitude != null &&
          Number.isFinite(obs.location.latitude) &&
          Number.isFinite(obs.location.longitude)
      ),
    [observations]
  );

  const observationPoints = useMemo<[number, number][]>(
    () =>
      locatedObservations.map((obs) => [
        obs.location!.latitude,
        obs.location!.longitude,
      ]),
    [locatedObservations]
  );

  const markerIcon = useMemo(() => {
    if (!leafletModule) return undefined;
    const color =
      (speciesDetails?.type && SPECIES_TYPE_TO_COLOR[speciesDetails.type]) || '#7a1f1f';
    return createArchivalMarkerIcon(leafletModule, color);
  }, [leafletModule, speciesDetails?.type]);

  if (authState.isLoading || !authState.userToken) return null;

  const unlockedDescriptions =
    speciesDetails?.descriptions?.slice(0, observations.length) || [];
  const nextLockedDescription =
    speciesDetails?.descriptions && speciesDetails.descriptions.length > observations.length
      ? speciesDetails.descriptions[observations.length]
      : null;
  const remainingCount =
    speciesDetails?.descriptions && speciesDetails.descriptions.length > observations.length
      ? speciesDetails.descriptions.length - observations.length
      : 0;

  const isOfflineActionDisabled = isOfflineCopy || !isOnline;
  const mainIllustrationUrl =
    cachedIllustrationUrl || resolveMediaUrl(speciesDetails?.illustration_url);
  const audioUrl = cachedAudioUrl || resolveMediaUrl(speciesDetails?.audio_description);
  const willAutoGenerateIllustration = Boolean(
    speciesDetails &&
      hasLoadedData &&
      !hasTriedGenerating &&
      !isOfflineActionDisabled &&
      ((observations.length > 0 && !speciesDetails.has_user_illustration) ||
        (observations.length === 0 &&
          !speciesDetails.illustration_transparent &&
          !speciesDetails.illustration_url))
  );
  const showPerObservationRarity =
    observations.length > 1 &&
    (new Set(observations.map((o) => o.rarity).filter(Boolean)).size > 1 ||
      new Set(observations.map((o) => (o.rarity_reason || '').trim()).filter(Boolean)).size > 1);

  return (
    <div className="page-background min-h-screen pb-16">
      <TopBar
        onBack={handleBack}
        title={
          speciesDetails?.type ? getDisciplineLabel(speciesDetails.type, language) : undefined
        }
      />

      {loadError ? (
        <div className="max-w-sm mx-auto px-5 pt-16">
          <div role="alert" className="folio-double-frame px-7 py-10 text-center">
            <p className="font-old-standard text-xl text-ink mb-2">
              {t('speciesDetail.unableToOpen')}
            </p>
            <p className="font-garamond italic text-base text-madder mb-6">
              {loadError}
            </p>
            <button
              type="button"
              onClick={() => fetchSpeciesAndObservations(speciesId)}
              className="btn-primary text-base py-2.5 px-6"
            >
              {t('common.tryAgain')}
            </button>
          </div>
        </div>
      ) : speciesDetails ? (
        <article className="max-w-lg mx-auto px-5 pt-4">
          {isOfflineCopy && (
            <div className="flex justify-center mb-3">
              <div
                role="status"
                className="inline-flex items-center gap-2 px-3 py-1 rounded-[3px] border border-ink/18 bg-vellum-tint/80 text-xs font-garamond italic text-ink-soft"
              >
                <span>{t('species.offlineCopy')}</span>
                {isOnline && (
                  <>
                    <span className="text-ink/25 not-italic" aria-hidden="true">·</span>
                    <button
                      type="button"
                      onClick={() => fetchSpeciesAndObservations(speciesId)}
                      className="not-italic font-medium text-oxblood hover:underline underline-offset-2"
                    >
                      {t('common.refresh')}
                    </button>
                  </>
                )}
              </div>
            </div>
          )}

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

            {mainIllustrationUrl ? (
              <div className="w-full aspect-[4/3] max-h-[330px] relative">
                <Image
                  key={mainIllustrationUrl}
                  src={mainIllustrationUrl}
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
                      {t('speciesDetail.sketchingFromObservation')}
                    </span>
                  </div>
                )}
              </div>
            ) : isGenerating || isGeneratingSketch || willAutoGenerateIllustration ? (
              <div className="w-full aspect-[4/3] flex flex-col items-center justify-center">
                <LoadingSpinner
                  label={
                    isGeneratingSketch || (willAutoGenerateIllustration && observations.length > 0)
                      ? t('speciesDetail.sketchingFromObservation')
                      : t('speciesDetail.creatingSketch')
                  }
                />
              </div>
            ) : (
              <div className="w-full py-10 px-4 flex flex-col items-center justify-center text-center">
                <FeatherIcon size={24} className="text-ink-muted/60 mb-2.5" />
                <p
                  role={sketchError ? 'alert' : undefined}
                  className={`text-sm font-garamond italic mb-3 ${
                    sketchError ? 'text-madder' : 'text-ink-muted'
                  }`}
                >
                  {sketchError || t('speciesDetail.noSketchYet')}
                </p>
                <button
                  type="button"
                  disabled={isOfflineActionDisabled}
                  onClick={() => {
                    if (observations.length > 0) {
                      generateUserSketch(lastFailedSketchObsId, lastFailedSketchObsId !== undefined);
                    } else {
                      generateContent(false, true);
                    }
                  }}
                  className="btn-secondary text-sm py-1.5 px-4 disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  {sketchError ? t('speciesDetail.retrySketch') : t('speciesDetail.createSketch')}
                </button>
              </div>
            )}

            {speciesDetails.has_user_illustration && !isGeneratingSketch && (
              <p className="mt-2 text-center text-xs font-garamond italic text-ink-muted flex items-center justify-center gap-1.5">
                <FeatherIcon size={12} className="text-oxblood/70" />
                <span>{t('speciesDetail.sketchedFromPhoto')}</span>
              </p>
            )}

            {mainIllustrationUrl && sketchError && !isGeneratingSketch && (
              <div role="alert" className="mt-2.5 flex items-center justify-center gap-3">
                <p className="text-xs font-garamond italic text-madder">{sketchError}</p>
                <button
                  type="button"
                  disabled={isOfflineActionDisabled}
                  onClick={() => {
                    if (observations.length > 0) {
                      generateUserSketch(lastFailedSketchObsId, lastFailedSketchObsId !== undefined);
                    } else {
                      generateContent(false, true);
                    }
                  }}
                  className="text-xs font-garamond font-medium text-oxblood hover:underline underline-offset-2 disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  {t('speciesDetail.retrySketch')}
                </button>
              </div>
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
            <div className="flex items-center justify-center gap-2.5 flex-wrap">
              <RarityBadge rarity={speciesDetails.rarity} />
              {speciesDetails.is_vagrant && (
                <span
                  title={t('rarity.vagrantTitle')}
                  className="inline-flex items-center rounded-[3px] border border-dashed border-oxblood/50 bg-oxblood-soft/85 px-2.5 py-0.5 font-old-standard text-[11px] uppercase tracking-[0.16em] text-oxblood"
                >
                  {t('rarity.vagrant')}
                </span>
              )}

              {isGeneratingAudio ? (
                <span className="inline-flex items-center gap-2 px-3 py-0.5 rounded-[3px] border border-ink/15 text-xs font-garamond italic text-ink-muted">
                  <span className="w-3 h-3 rounded-full border border-oxblood border-t-transparent animate-spin" />
                  {t('speciesDetail.preparingAudio')}
                </span>
              ) : audioUrl ? (
                <>
                  <motion.button
                    type="button"
                    whileHover={{ scale: 1.03 }}
                    whileTap={{ scale: 0.96 }}
                    transition={SPRING_TACTILE}
                    onClick={handlePlayPause}
                    aria-label={
                      isPlaying
                        ? t('speciesDetail.pauseAudioAria')
                        : t('speciesDetail.playAudioAria')
                    }
                    className={`inline-flex items-center gap-2 px-3.5 py-0.5 rounded-[3px] border text-[15px] font-garamond transition-colors ${
                      isPlaying
                        ? 'bg-oxblood text-vellum-tint border-oxblood-dark'
                        : 'bg-vellum-tint/70 text-ink border-ink/28 hover:border-oxblood hover:text-oxblood'
                    }`}
                  >
                    {isPlaying ? <PauseIcon size={12} /> : <PlayIcon size={12} />}
                    <span>{isPlaying ? t('speciesDetail.pause') : t('speciesDetail.listen')}</span>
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
                    src={audioUrl}
                    onPlay={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                    onEnded={() => setIsPlaying(false)}
                  />
                </>
              ) : audioError ? (
                <button
                  type="button"
                  disabled={isOfflineActionDisabled}
                  onClick={generateAudioDescription}
                  className="inline-flex items-center gap-1.5 px-3 py-0.5 rounded-[3px] border border-madder/35 text-xs font-garamond text-madder hover:border-oxblood hover:text-oxblood transition-colors disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  <span>{audioError}</span>
                  <span className="underline underline-offset-2 font-medium">{t('common.retry')}</span>
                </button>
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
                  discoveryObservation
                    ? t('speciesDetail.onDate', {
                        date: formatObservationDate(discoveryObservation.datetime),
                      })
                    : ''
                )}
              </p>
            ))}

            {isGenerating && unlockedDescriptions.length === 0 && (
              <p className="font-garamond italic text-center text-ink-muted py-4">
                {t('speciesDetail.loadingNotes')}
              </p>
            )}

            {descriptionError && !isGenerating && unlockedDescriptions.length === 0 && (
              <div role="alert" className="text-center py-4 space-y-2">
                <p className="font-garamond italic text-madder">{descriptionError}</p>
                <button
                  type="button"
                  disabled={isOfflineActionDisabled}
                  onClick={() => generateContent(true, false)}
                  className="btn-secondary text-sm py-1.5 px-4 disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  {t('speciesDetail.retryNotes')}
                </button>
              </div>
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
                    <strong className="not-italic font-semibold text-oxblood">{remainingCount}</strong>{' '}
                    {remainingCount === 1
                      ? t('speciesDetail.moreObsOne')
                      : t('speciesDetail.moreObsMany')}
                  </span>
                </div>
              </div>
            )}
          </motion.section>

          {/* Observations — single combined sightings map + tipped-in photographic plates */}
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
                  {t('speciesDetail.fieldObservations')}
                </h2>
                <span className="flex-1 h-px bg-ink/18" />
              </div>

              {/* Single combined sightings map for all geolocated observations */}
              {locatedObservations.length > 0 && leafletModule && markerIcon && (
                <div className="mb-6 bg-vellum-tint p-1.5 border border-ink/20 shadow-[0_3px_10px_-3px_rgba(36,25,17,0.2)]">
                  <div className="w-full h-48 relative z-0 overflow-hidden">
                    <MapContainer
                      center={observationPoints[0]}
                      zoom={13}
                      scrollWheelZoom={false}
                      dragging={true}
                      zoomControl={true}
                      attributionControl={true}
                      className="h-full w-full"
                    >
                      <FitObservationBounds points={observationPoints} />
                      <TileLayer
                        className="archival-map-tiles"
                        attribution={MAP_TILE_ATTRIBUTION}
                        url={MAP_TILE_URL}
                        subdomains={MAP_TILE_SUBDOMAINS}
                        maxZoom={MAP_TILE_MAX_ZOOM}
                        crossOrigin={MAP_TILE_CROSS_ORIGIN}
                        referrerPolicy={MAP_TILE_REFERRER_POLICY}
                      />
                      {locatedObservations.map((obs) => (
                        <Marker
                          key={obs.id}
                          position={[obs.location!.latitude, obs.location!.longitude]}
                          icon={markerIcon}
                        >
                          <Popup>
                            <div className="text-center font-garamond text-xs text-ink">
                              <p className="font-semibold">{formatObservationDate(obs.datetime)}</p>
                              <p className="text-ink-muted tabular-nums mt-0.5">
                                {formatCoordinates(obs.location!.latitude, obs.location!.longitude)}
                              </p>
                            </div>
                          </Popup>
                        </Marker>
                      ))}
                    </MapContainer>
                  </div>
                </div>
              )}

              {deleteError && (
                <p role="alert" className="text-center text-sm font-garamond italic text-madder mb-4">
                  {deleteError}
                </p>
              )}

              <div className="space-y-6">
                {observations.map((obs) => {
                  const obsImgUrl = resolveMediaUrl(obs.image);
                  const hasCoords =
                    obs.location != null &&
                    obs.location.latitude != null &&
                    obs.location.longitude != null;

                  return (
                    <figure key={obs.id} className="border-b border-ink/12 pb-5 last:border-b-0">
                      {obsImgUrl && (
                        <button
                          type="button"
                          className="w-full aspect-[4/3] max-h-72 relative bg-vellum-tint p-1.5 border border-ink/20 shadow-[0_3px_10px_-3px_rgba(36,25,17,0.2)] cursor-pointer group block"
                          onClick={() => setPreviewImage(obsImgUrl)}
                          aria-label={t('speciesDetail.inspectPhotoAria', {
                            date: formatObservationDate(obs.datetime),
                          })}
                        >
                          <div className="relative w-full h-full overflow-hidden">
                            <Image
                              src={obsImgUrl}
                              alt={t('speciesDetail.observationAlt')}
                              fill
                              className="object-cover transition-transform duration-300 group-hover:scale-105"
                            />
                          </div>
                        </button>
                      )}

                      {Array.isArray(obs.extra_photos) && obs.extra_photos.length > 0 && (
                        <div className="mt-2 flex items-center justify-center gap-2 flex-wrap">
                          {obs.extra_photos.map((extra) => {
                            const extraUrl = resolveMediaUrl(extra.image);
                            if (!extraUrl) return null;
                            const organLabel =
                              (obs.type || speciesDetails.type) === 'plant'
                                ? formatOrganBadge(extra.organ, language)
                                : null;
                            return (
                              <button
                                key={extra.id}
                                type="button"
                                onClick={() => setPreviewImage(extraUrl)}
                                aria-label={
                                  organLabel
                                    ? t('speciesDetail.inspectExtraOrganAria', {
                                        organ: organLabel.toLowerCase(),
                                      })
                                    : t('speciesDetail.inspectExtraAria')
                                }
                                className="relative w-16 h-16 bg-vellum-tint p-0.5 border border-ink/20 shadow-sm overflow-hidden group rounded-[2px] flex-shrink-0"
                              >
                                <div className="relative w-full h-full overflow-hidden">
                                  <Image
                                    src={extraUrl}
                                    alt={
                                      organLabel
                                        ? t('speciesDetail.extraOrganAlt', { organ: organLabel })
                                        : t('speciesDetail.extraAlt')
                                    }
                                    fill
                                    className="object-cover transition-transform duration-200 group-hover:scale-105"
                                  />
                                </div>
                                {organLabel && (
                                  <span className="absolute bottom-0.5 left-0.5 right-0.5 bg-ink/70 text-vellum-tint text-[10px] leading-tight font-garamond px-1 py-0.5 truncate rounded-[1px]">
                                    {organLabel}
                                  </span>
                                )}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      <figcaption className="text-sm font-garamond italic text-center mt-2.5 text-ink-muted space-y-1">
                        <div className="flex items-center justify-center gap-1.5 flex-wrap">
                          <span>
                            {t('speciesDetail.recordedOn', {
                              date: formatObservationDate(obs.datetime),
                            })}
                          </span>
                          {showPerObservationRarity && obs.rarity && (
                            <span className="not-italic inline-flex items-center">
                              <RarityBadge rarity={obs.rarity} size="sm" />
                            </span>
                          )}
                          {obs.is_vagrant && (
                            <span
                              title={t('rarity.vagrantTitle')}
                              className="not-italic inline-flex items-center rounded-[3px] border border-dashed border-oxblood/50 bg-oxblood-soft/85 px-2 py-0.5 font-old-standard text-[10px] uppercase tracking-[0.15em] text-oxblood"
                            >
                              {t('rarity.vagrant')}
                            </span>
                          )}
                        </div>
                        {showPerObservationRarity && obs.rarity_reason && (
                          <p className="text-xs font-garamond italic text-ink-muted max-w-sm mx-auto leading-snug">
                            {obs.rarity_reason}
                          </p>
                        )}
                        {hasCoords && (
                          <div>
                            <button
                              type="button"
                              onClick={() =>
                                setMapModal({
                                  lat: obs.location!.latitude,
                                  lng: obs.location!.longitude,
                                })
                              }
                              className="inline-flex items-center gap-1 text-xs not-italic font-garamond text-ink-soft hover:text-oxblood transition-colors tabular-nums"
                            >
                              <MapPinIcon size={12} className="text-oxblood" />
                              <span>
                                {formatCoordinates(
                                  obs.location!.latitude,
                                  obs.location!.longitude
                                )}
                              </span>
                            </button>
                          </div>
                        )}
                      </figcaption>

                      <div className="mt-2.5 flex items-center justify-center gap-2.5 flex-wrap">
                        {speciesDetails.user_illustration_observation_id === obs.id ? (
                          <>
                            <span className="inline-flex items-center gap-1 text-xs font-garamond italic text-verdigris">
                              <FeatherIcon size={12} />
                              <span>{t('speciesDetail.currentSketch')}</span>
                            </span>
                            <span className="text-ink/25" aria-hidden="true">·</span>
                            <button
                              type="button"
                              onClick={() => generateUserSketch(obs.id, true)}
                              disabled={isGeneratingSketch || isOfflineActionDisabled}
                              className="inline-flex items-center gap-1.5 text-xs font-garamond text-oxblood hover:underline underline-offset-2 disabled:opacity-45 disabled:cursor-not-allowed transition-opacity"
                            >
                              {sketchingObservationId === obs.id ? (
                                <>
                                  <span className="w-2.5 h-2.5 rounded-full border border-oxblood border-t-transparent animate-spin" />
                                  <span>{t('speciesDetail.sketching')}</span>
                                </>
                              ) : (
                                <span>{t('speciesDetail.resketch')}</span>
                              )}
                            </button>
                          </>
                        ) : (
                          <button
                            type="button"
                            onClick={() => generateUserSketch(obs.id, true)}
                            disabled={isGeneratingSketch || isOfflineActionDisabled}
                            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-[3px] border border-ink/22 bg-vellum-tint/70 text-xs font-garamond text-ink hover:border-oxblood hover:text-oxblood disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
                          >
                            {sketchingObservationId === obs.id ? (
                              <>
                                <span className="w-2.5 h-2.5 rounded-full border border-oxblood border-t-transparent animate-spin" />
                                <span>{t('speciesDetail.sketching')}</span>
                              </>
                            ) : (
                              <>
                                <FeatherIcon size={12} />
                                <span>{t('speciesDetail.sketchFromPhoto')}</span>
                              </>
                            )}
                          </button>
                        )}

                        <span className="text-ink/25" aria-hidden="true">·</span>

                        <button
                          type="button"
                          onClick={() => {
                            setConfirmDeleteId(null);
                            setCorrectingObs(obs);
                          }}
                          disabled={deletingId !== null || isOfflineActionDisabled}
                          className="text-xs font-garamond text-ink-soft hover:text-oxblood transition-colors disabled:opacity-45 disabled:cursor-not-allowed"
                        >
                          {t('speciesDetail.changeSpecies')}
                        </button>

                        <span className="text-ink/25" aria-hidden="true">·</span>

                        {confirmDeleteId === obs.id && !isOfflineActionDisabled ? (
                          <span className="inline-flex items-center gap-2 text-xs font-garamond">
                            <span className="text-madder italic">{t('speciesDetail.deleteConfirmPrompt')}</span>
                            <button
                              type="button"
                              onClick={() => handleDeleteObservation(obs.id)}
                              disabled={deletingId === obs.id}
                              className="px-2 py-0.5 rounded-[3px] bg-madder text-vellum-tint font-medium hover:opacity-90 disabled:opacity-50"
                            >
                              {deletingId === obs.id ? t('common.deleting') : t('common.confirm')}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              disabled={deletingId === obs.id}
                              className="text-ink-muted hover:text-ink"
                            >
                              {t('common.cancel')}
                            </button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              setDeleteError(null);
                              setConfirmDeleteId(obs.id);
                            }}
                            disabled={deletingId !== null || isOfflineActionDisabled}
                            className="text-xs font-garamond text-ink-muted hover:text-madder transition-colors disabled:opacity-45 disabled:cursor-not-allowed"
                          >
                            {t('common.delete')}
                          </button>
                        )}
                      </div>
                    </figure>
                  );
                })}
              </div>
            </motion.section>
          )}
        </article>
      ) : (
        <div className="flex justify-center py-28">
          <LoadingSpinner label={t('speciesDetail.loading')} />
        </div>
      )}

      {/* Change species modal */}
      <AnimatePresence>
        {correctingObs && speciesDetails && (
          <CorrectSpeciesModal
            observation={correctingObs}
            currentSpeciesId={speciesDetails.id}
            currentSpeciesType={speciesDetails.type}
            onClose={() => setCorrectingObs(null)}
            onObservationUpdated={(updated: CorrectSpeciesObservation) => {
              setObservations((prev) =>
                prev.map((item) =>
                  item.id === updated.id
                    ? {
                        ...item,
                        type: updated.type ?? item.type,
                        organ: updated.organ ?? item.organ,
                        identification_response:
                          updated.identification_response ?? item.identification_response,
                      }
                    : item
                )
              );
            }}
            onReassigned={(newSpeciesId) => {
              setCorrectingObs(null);
              profileMethods.fetchProfile();
              if (newSpeciesId && newSpeciesId !== speciesId) {
                router.replace(`/species/detail?id=${newSpeciesId}`);
              } else {
                fetchSpeciesAndObservations(speciesId);
              }
            }}
          />
        )}
      </AnimatePresence>

      {/* Full-size photo lightbox */}
      <AnimatePresence>
        {previewImage && (
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={t('speciesDetail.photoPreviewAria')}
            variants={modalBackdrop}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="fixed inset-0 z-[1000] bg-ink/90 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setPreviewImage(null)}
          >
            <button
              type="button"
              aria-label={t('speciesDetail.closePreviewAria')}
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
              onClick={(e) => e.stopPropagation()}
            >
              <Image
                src={previewImage}
                alt={t('speciesDetail.fullSizeAlt')}
                fill
                className="object-contain"
              />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Full-size map modal */}
      <AnimatePresence>
        {mapModal && leafletModule && (
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={t('speciesDetail.locationMapAria')}
            variants={modalBackdrop}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="fixed inset-0 z-[1000] bg-ink/85 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setMapModal(null)}
          >
            <button
              type="button"
              aria-label={t('speciesDetail.closeMapAria')}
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
                {markerIcon && (
                  <Marker position={[mapModal.lat, mapModal.lng]} icon={markerIcon} />
                )}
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
