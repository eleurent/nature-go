'use client';

import { useEffect, useState, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { MAX_EXTRA_PHOTOS, useObservation } from '@/contexts/ObservationContext';
import { useSpecimenQueue } from '@/contexts/SpecimenQueueContext';
import { useNotifications } from '@/contexts/NotificationContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { api, endpoints } from '@/lib/api';
import { clearActiveDraft, normalizeSpecimenOrgan } from '@/lib/specimenQueue';
import AchievementModal, { Achievements } from '@/lib/AchievementModal';
import TopBar from '@/components/ui/TopBar';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';

const PROBABILITY_THRESHOLD = 0.00005;
const NUM_CANDIDATES = 10;

interface IdentificationResult {
  species: {
    id: number;
    commonNames: string[];
    scientificNameWithoutAuthor: string;
  };
  confidence: number;
}

function hasAchievementSlides(achievements?: Achievements | null): boolean {
  if (!achievements) return false;
  return Boolean(
    (achievements.new_species && achievements.species_name) ||
      achievements.level_up ||
      (achievements.poster_updates && achievements.poster_updates.length > 0) ||
      (achievements.milestones && achievements.milestones.length > 0)
  );
}

export default function ObservationSelectPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationState, observationMethods } = useObservation();
  const { enqueueSpecimen, updateSpecimen, removeSpecimen, isAvailable } =
    useSpecimenQueue();
  const { enqueueNotifications, markAsRead } = useNotifications();
  const { profileMethods } = useUserProfile();
  const isOnline = useOnlineStatus();

  const [isLoading, setIsLoading] = useState(!observationState.data);
  const [isConfirming, setIsConfirming] = useState(false);
  const [identifyError, setIdentifyError] = useState<string | null>(null);
  const [isNetworkFailure, setIsNetworkFailure] = useState(false);
  const [isSavingToSatchel, setIsSavingToSatchel] = useState(false);
  const [satchelSaveError, setSatchelSaveError] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [lastSelectedIndex, setLastSelectedIndex] = useState<number | null>(null);
  const [xpModalVisible, setXpModalVisible] = useState(false);
  const navigatingAwayRef = useRef(false);
  const hasSubmittedRef = useRef(false);

  const sendObservation = useCallback(async () => {
    if (!observationState.image) return;
    try {
      setIsLoading(true);
      setIdentifyError(null);
      setIsNetworkFailure(false);
      setSatchelSaveError(null);
      setConfirmError(null);

      const formData = new FormData();
      formData.append('image', observationState.image);
      formData.append('type', observationState.type);
      // Backend Observation.ORGAN_CHOICES uses 'whole' (which plantnet maps to 'auto')
      formData.append(
        'organ',
        observationState.organ === 'auto' ? 'whole' : observationState.organ
      );
      if (observationState.location) {
        formData.append('location', JSON.stringify(observationState.location));
      }
      if (observationState.datetime) {
        formData.append('datetime', observationState.datetime);
      }
      if (observationState.extraPhotos.length > 0) {
        for (const extra of observationState.extraPhotos.slice(0, MAX_EXTRA_PHOTOS)) {
          formData.append('extra_images', extra.image);
          const normalizedExtraOrgan =
            observationState.type === 'plant'
              ? extra.organ === 'auto'
                ? 'whole'
                : normalizeSpecimenOrgan(extra.organ)
              : 'whole';
          formData.append('extra_organs', normalizedExtraOrgan);
        }
      }

      const response = await api.post(endpoints.observations.create, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      observationMethods.setObservationData(response.data);

      // If this came from a queued item, persist the server draft so it stays ready if interrupted
      if (observationState.queueId && response.data?.id) {
        updateSpecimen(observationState.queueId, {
          status: 'ready',
          errorMessage: undefined,
          serverObservationId: response.data.id,
          identificationResponse: response.data,
        }).catch(() => {});
      }
    } catch (err) {
      console.error('Failed to identify species:', err);
      const networkErr = !axios.isAxiosError(err) || !err.response;
      setIsNetworkFailure(networkErr);
      setIdentifyError(
        networkErr
          ? 'Connection lost before identification finished. Save it offline and identify it when you are back online.'
          : 'Could not identify this photo. Please try again.'
      );
    } finally {
      setIsLoading(false);
    }
  }, [
    observationState.image,
    observationState.extraPhotos,
    observationState.type,
    observationState.organ,
    observationState.location,
    observationState.datetime,
    observationState.queueId,
    observationMethods,
    updateSpecimen,
  ]);

  useEffect(() => {
    if (navigatingAwayRef.current) return;
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (!observationState.draftHydrated) return;

    if (!observationState.image) {
      router.replace('/camera');
      return;
    }

    // Already populated (e.g. from a 'ready' pending observation) — skip POST
    if (observationState.data) {
      setIsLoading(false);
      return;
    }

    // Prevent React StrictMode double-POST
    if (hasSubmittedRef.current) return;
    hasSubmittedRef.current = true;
    sendObservation();
  }, [
    authState.isLoading,
    authState.userToken,
    observationState.draftHydrated,
    observationState.image,
    observationState.data,
    router,
    sendObservation,
  ]);

  const handleSaveToSatchel = async () => {
    if (!observationState.image || isSavingToSatchel) return;
    setSatchelSaveError(null);
    setIsSavingToSatchel(true);

    try {
      const normalizedOrgan =
        observationState.type === 'plant'
          ? normalizeSpecimenOrgan(observationState.organ)
          : 'whole';
      const datetime = observationState.datetime || new Date().toISOString();

      if (observationState.queueId) {
        await updateSpecimen(observationState.queueId, {
          type: observationState.type,
          organ: normalizedOrgan,
          location: observationState.location,
          datetime,
          status: 'pending',
          errorMessage: undefined,
        });
      } else {
        await enqueueSpecimen({
          imageBase64: observationState.image,
          type: observationState.type,
          organ: normalizedOrgan,
          datetime,
          location: observationState.location,
        });
      }

      navigatingAwayRef.current = true;
      observationMethods.clearObservation();
      router.replace('/queue');
    } catch (err) {
      setSatchelSaveError(
        err instanceof Error
          ? err.message
          : 'Could not save this observation offline.'
      );
      setIsSavingToSatchel(false);
    }
  };

  const finishAndNavigate = useCallback(
    (data?: typeof observationState.data) => {
      const obsData = data ?? observationState.data;
      navigatingAwayRef.current = true;
      setXpModalVisible(false);
      const notifIds = (obsData?.notifications || []).map((n) => n.id);
      if (notifIds.length > 0) {
        markAsRead(notifIds);
      }
      profileMethods.fetchProfile();

      const speciesId = obsData?.species;
      const speciesType = obsData?.type;
      observationMethods.clearObservation();

      if (speciesId) {
        router.replace(
          `/species/detail?id=${speciesId}&type=${speciesType || 'bird'}&fromObservation=true`
        );
      } else {
        router.replace('/home');
      }
    },
    [observationState.data, markAsRead, profileMethods, observationMethods, router]
  );

  const confirmSpecies = async (originalSpeciesIndex: number) => {
    if (!observationState.data || isConfirming) return;

    setLastSelectedIndex(originalSpeciesIndex);
    setConfirmError(null);

    try {
      setIsConfirming(true);
      const formData = new FormData();
      formData.append('species', originalSpeciesIndex.toString());

      const response = await api.patch(
        endpoints.observations.update(observationState.data.id),
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );

      // Remove from offline queue (IDB only — preserve confirmed server observation) & clear active draft
      if (observationState.queueId) {
        removeSpecimen(observationState.queueId).catch(() => {});
      }
      clearActiveDraft().catch(() => {});

      if (response.data?.notifications?.length) {
        enqueueNotifications(response.data.notifications, { showToast: false });
      }
      observationMethods.setObservationData(response.data);

      // Start generating the user's photo-anchored sketch in the background while
      // they view the discovery & XP modal so it is ready on the species sheet.
      if (response.data?.achievements?.new_species && response.data?.species) {
        api
          .post(
            endpoints.species.generateUserIllustration(response.data.species),
            { observation_id: response.data.id },
            { timeout: 60000 }
          )
          .catch(() => {
            // Species detail page will retry automatically if needed.
          });
      }

      const hasXp =
        response.data?.xp && typeof response.data.xp.total === 'number';
      const hasAchievements = hasAchievementSlides(response.data?.achievements);

      if (hasXp || hasAchievements) {
        setXpModalVisible(true);
      } else {
        // Avoid soft-lock when XP/achievements are absent
        setIsConfirming(false);
        finishAndNavigate(response.data);
      }
    } catch (err) {
      console.error('Failed to confirm species:', err);
      setConfirmError('Failed to save observation. Please try again.');
      setIsConfirming(false);
    }
  };

  if (authState.isLoading || !authState.userToken) return null;

  if (!observationState.draftHydrated) {
    return (
      <div className="page-background min-h-screen flex items-center justify-center p-6">
        <LoadingSpinner size="lg" label="Loading..." />
      </div>
    );
  }

  const rawResults = observationState.data?.identification_response?.results;
  const hasResults = Array.isArray(rawResults);
  const candidates = hasResults
    ? rawResults
        .map((result: IdentificationResult, originalIndex: number) => ({
          result,
          originalIndex,
        }))
        .filter(({ result }) => result.confidence >= PROBABILITY_THRESHOLD)
        .slice(0, NUM_CANDIDATES)
    : [];
  const emptyResults = hasResults && candidates.length === 0;

  const modalXp =
    observationState.data?.xp &&
    typeof observationState.data.xp.total === 'number'
      ? observationState.data.xp
      : undefined;
  const modalAchievements = hasAchievementSlides(observationState.data?.achievements)
    ? observationState.data?.achievements
    : undefined;

  const showSaveToSatchelOption = (isNetworkFailure || !isOnline) && isAvailable;

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar
        onBack={() => {
          const fromQueue = Boolean(observationState.queueId);
          observationMethods.clearObservation();
          router.replace(fromQueue ? '/queue' : '/camera');
        }}
        title="Identification"
      />

      <div className="max-w-md mx-auto px-5 pt-2">
        {observationState.image && (
          <div className="folio-plate rounded-xl p-2 mb-5">
            <div className="w-full h-44 relative rounded-lg overflow-hidden">
              <Image
                src={`data:image/jpeg;base64,${observationState.image}`}
                alt="Captured photo"
                fill
                className="object-cover"
              />
            </div>
            {observationState.extraPhotos.length > 0 && (
              <div className="mt-2 flex items-center gap-2 overflow-x-auto no-scrollbar">
                {observationState.extraPhotos.map((photo, index) => (
                  <div
                    key={index}
                    className="w-12 h-12 relative rounded-md overflow-hidden border border-ink/20 bg-vellum-deep flex-shrink-0"
                  >
                    <Image
                      src={`data:image/jpeg;base64,${photo.image}`}
                      alt={`Additional photo ${index + 1}`}
                      fill
                      className="object-cover"
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {isLoading ? (
          <div className="folio-card rounded-xl py-12 px-6 flex flex-col items-center">
            <LoadingSpinner size="lg" label="Identifying..." />
          </div>
        ) : identifyError ? (
          <div className="folio-card rounded-xl p-7 text-center">
            <p className="font-garamond text-lg text-madder mb-5 leading-relaxed">
              {identifyError}
            </p>
            {satchelSaveError && (
              <p className="font-garamond text-sm text-madder mb-4">
                {satchelSaveError}
              </p>
            )}
            <div className="flex flex-col gap-2.5">
              {showSaveToSatchelOption && (
                <button
                  type="button"
                  onClick={handleSaveToSatchel}
                  disabled={isSavingToSatchel}
                  className="btn-primary text-base py-2.5 px-7 w-full"
                >
                  {isSavingToSatchel ? 'Saving...' : 'Save offline'}
                </button>
              )}
              <button
                type="button"
                onClick={() => sendObservation()}
                disabled={isSavingToSatchel}
                className={
                  showSaveToSatchelOption
                    ? 'btn-secondary text-base py-2.5 px-7 w-full'
                    : 'btn-primary text-base py-2.5 px-7'
                }
              >
                Try again
              </button>
            </div>
          </div>
        ) : emptyResults ? (
          <div className="folio-card rounded-xl p-7 text-center">
            <p className="font-old-standard text-xl text-ink mb-2">
              No close match found
            </p>
            <p className="font-garamond italic text-base text-ink-soft mb-6">
              Try taking another photo a little closer or in clearer light.
            </p>
            <button
              type="button"
              onClick={() => {
                const fromQueue = Boolean(observationState.queueId);
                observationMethods.clearObservation();
                router.replace(fromQueue ? '/queue' : '/camera');
              }}
              className="btn-primary text-base py-2.5 px-7"
            >
              {observationState.queueId ? 'Back to pending observations' : 'Try again'}
            </button>
          </div>
        ) : (
          <div>
            <h1 className="text-xl font-old-standard text-center text-ink mb-4">
              Select the matching species
            </h1>

            {confirmError && (
              <div
                role="alert"
                className="folio-card rounded-xl p-4 mb-4 flex items-center justify-between gap-3 border-madder/40"
              >
                <p className="font-garamond text-base text-madder leading-snug">
                  {confirmError}
                </p>
                {lastSelectedIndex !== null && (
                  <button
                    type="button"
                    onClick={() => confirmSpecies(lastSelectedIndex)}
                    disabled={isConfirming}
                    className="btn-primary text-sm py-1.5 px-4 flex-shrink-0"
                  >
                    Retry
                  </button>
                )}
              </div>
            )}

            <motion.div
              variants={folioContainer}
              initial="hidden"
              animate="visible"
              className="space-y-3"
            >
              {candidates.map(({ result: candidate, originalIndex }, displayIndex) => {
                const pct = Math.round(candidate.confidence * 100);
                return (
                  <motion.div
                    key={candidate.species.id ?? originalIndex}
                    variants={folioItem}
                    className="folio-card rounded-xl p-3.5 flex items-center justify-between gap-3"
                  >
                    <div className="flex-1 min-w-0">
                      <span className="font-garamond font-semibold text-lg text-ink block leading-snug">
                        {candidate.species.commonNames?.length > 0
                          ? candidate.species.commonNames[0]
                          : candidate.species.scientificNameWithoutAuthor}
                      </span>
                      <span className="text-sm font-garamond italic text-ink-muted block truncate">
                        {candidate.species.scientificNameWithoutAuthor}
                      </span>
                      <div className="mt-2 flex items-center gap-2">
                        <div className="h-1.5 flex-1 max-w-[110px] rounded-full bg-vellum-deep overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${Math.max(4, pct)}%` }}
                            transition={{
                              duration: 0.55,
                              delay: Math.min(displayIndex * 0.05, 0.35),
                              ease: EASE_FOLIO,
                            }}
                            className="h-full rounded-full bg-verdigris"
                          />
                        </div>
                        <span className="text-xs font-garamond text-ink-soft tabular-nums">
                          {pct}%
                        </span>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => confirmSpecies(originalIndex)}
                      disabled={isConfirming}
                      className="px-4 py-2 rounded-md bg-verdigris hover:bg-verdigris-dark text-vellum-tint font-garamond text-base font-medium transition-colors disabled:opacity-45 flex-shrink-0"
                    >
                      {isConfirming && lastSelectedIndex === originalIndex ? '...' : 'Select'}
                    </button>
                  </motion.div>
                );
              })}
            </motion.div>
          </div>
        )}
      </div>

      <AnimatePresence>
        {xpModalVisible && (modalXp || modalAchievements) && (
          <AchievementModal
            xp={modalXp}
            achievements={modalAchievements}
            onClose={() => finishAndNavigate()}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
