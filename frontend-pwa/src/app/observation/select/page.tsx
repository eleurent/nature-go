'use client';

import { useEffect, useState, useRef } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useNotifications } from '@/contexts/NotificationContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { api, endpoints } from '@/lib/api';
import AchievementModal from '@/lib/AchievementModal';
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

export default function ObservationSelectPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationState, observationMethods } = useObservation();
  const { enqueueNotifications, markAsRead } = useNotifications();
  const { profileMethods } = useUserProfile();
  const [isLoading, setIsLoading] = useState(true);
  const [isConfirming, setIsConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [xpModalVisible, setXpModalVisible] = useState(false);
  const navigatingAwayRef = useRef(false);

  useEffect(() => {
    if (navigatingAwayRef.current) return;
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (!observationState.image) {
      router.replace('/camera');
      return;
    }

    if (!observationState.data) {
      sendObservation();
    } else {
      setIsLoading(false);
    }
  }, [authState.isLoading, authState.userToken, observationState.image]); // eslint-disable-line react-hooks/exhaustive-deps

  const sendObservation = async () => {
    try {
      setIsLoading(true);
      setError(null);

      const formData = new FormData();
      formData.append('image', observationState.image!);
      formData.append('type', observationState.type);
      formData.append('organ', observationState.organ);
      if (observationState.location) {
        formData.append('location', JSON.stringify(observationState.location));
      }
      if (observationState.datetime) {
        formData.append('datetime', observationState.datetime);
      }

      const response = await api.post(endpoints.observations.create, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      observationMethods.setObservationData(response.data);
    } catch (err) {
      console.error('Failed to identify species:', err);
      setError('Could not identify this photo. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const confirmSpecies = async (speciesIndex: number) => {
    if (!observationState.data) return;

    try {
      setIsConfirming(true);
      const formData = new FormData();
      formData.append('species', speciesIndex.toString());

      const response = await api.patch(
        endpoints.observations.update(observationState.data.id),
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );

      if (response.data?.notifications?.length) {
        enqueueNotifications(response.data.notifications, { showToast: false });
      }
      observationMethods.setObservationData(response.data);
      setXpModalVisible(true);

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
    } catch (err) {
      console.error('Failed to confirm species:', err);
      setError('Failed to save observation. Please try again.');
      setIsConfirming(false);
    }
  };

  const onXPModalClose = () => {
    navigatingAwayRef.current = true;
    setXpModalVisible(false);
    const notifIds = (observationState.data?.notifications || []).map((n) => n.id);
    if (notifIds.length > 0) {
      markAsRead(notifIds);
    }
    profileMethods.fetchProfile();

    const speciesId = observationState.data?.species;
    const speciesType = observationState.data?.type;
    observationMethods.clearObservation();

    if (speciesId) {
      router.replace(`/species/detail?id=${speciesId}&type=${speciesType || 'bird'}&fromObservation=true`);
    } else {
      router.replace('/home');
    }
  };

  if (authState.isLoading || !authState.userToken) return null;

  const hasResults = observationState.data?.identification_response?.results;
  const candidates = hasResults
    ? observationState.data!.identification_response!.results
        .filter((r: IdentificationResult) => r.confidence >= PROBABILITY_THRESHOLD)
        .slice(0, NUM_CANDIDATES)
    : [];
  const emptyResults = hasResults && candidates.length === 0;

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar
        onBack={() => {
          observationMethods.clearObservation();
          router.replace('/camera');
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
          </div>
        )}

        {isLoading ? (
          <div className="folio-card rounded-xl py-12 px-6 flex flex-col items-center">
            <LoadingSpinner size="lg" label="Identifying specimen..." />
          </div>
        ) : error ? (
          <div className="folio-card rounded-xl p-7 text-center">
            <p className="font-garamond text-lg text-madder mb-5">{error}</p>
            <button onClick={sendObservation} className="btn-primary text-base py-2.5 px-7">
              Try again
            </button>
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
              onClick={() => {
                observationMethods.clearObservation();
                router.replace('/camera');
              }}
              className="btn-primary text-base py-2.5 px-7"
            >
              Try again
            </button>
          </div>
        ) : (
          <div>
            <h1 className="text-xl font-old-standard text-center text-ink mb-4">
              Select the matching species
            </h1>
            <motion.div
              variants={folioContainer}
              initial="hidden"
              animate="visible"
              className="space-y-3"
            >
              {candidates.map((candidate: IdentificationResult, index: number) => {
                const pct = Math.round(candidate.confidence * 100);
                return (
                  <motion.div
                    key={index}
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
                            transition={{ duration: 0.55, delay: index * 0.05, ease: EASE_FOLIO }}
                            className="h-full rounded-full bg-verdigris"
                          />
                        </div>
                        <span className="text-xs font-garamond text-ink-soft tabular-nums">
                          {pct}%
                        </span>
                      </div>
                    </div>

                    <button
                      onClick={() => confirmSpecies(index)}
                      disabled={isConfirming}
                      className="px-4 py-2 rounded-md bg-verdigris hover:bg-verdigris-dark text-vellum-tint font-garamond text-base font-medium transition-colors disabled:opacity-45 flex-shrink-0"
                    >
                      {isConfirming ? '...' : 'Select'}
                    </button>
                  </motion.div>
                );
              })}
            </motion.div>
          </div>
        )}
      </div>

      <AnimatePresence>
        {xpModalVisible && observationState.data?.xp && (
          <AchievementModal
            xp={observationState.data.xp}
            achievements={observationState.data.achievements}
            onClose={onXPModalClose}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
