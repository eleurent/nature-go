'use client';

import { useEffect, useState, useMemo, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Image from 'next/image';
import dynamic from 'next/dynamic';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useLocation } from '@/contexts/LocationContext';
import { useSpecimenQueue } from '@/contexts/SpecimenQueueContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import {
  blobToBase64,
  getSpecimen,
  normalizeSpecimenOrgan,
} from '@/lib/specimenQueue';
import TopBar from '@/components/ui/TopBar';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import {
  BirdIcon,
  FlowerIcon,
  InsectIcon,
  LeafIcon,
  MapPinIcon,
} from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, SPRING_TACTILE } from '@/lib/motion';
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
const MapClickHandler = dynamic(
  () => import('@/components/MapClickHandler'),
  { ssr: false }
);

interface TypeButtonProps {
  icon?: React.ReactNode;
  label: string;
  selected: boolean;
  onClick: () => void;
  compact?: boolean;
}

function TypeButton({ icon, label, selected, onClick, compact = false }: TypeButtonProps) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.96 }}
      transition={SPRING_TACTILE}
      onClick={onClick}
      aria-pressed={selected}
      className={`flex items-center justify-center gap-1.5 rounded-lg border font-garamond transition-all ${
        compact ? 'px-2.5 py-2 text-[15px]' : 'flex-1 px-3.5 py-2.5 text-base'
      } ${
        selected
          ? 'bg-verdigris text-vellum-tint border-verdigris-dark shadow-sm'
          : 'folio-plate text-ink-soft hover:text-ink hover:border-ink/30'
      }`}
    >
      {icon}
      <span>{label}</span>
    </motion.button>
  );
}

const PLANT_ORGANS: {
  value: 'auto' | 'leaf' | 'flower' | 'fruit' | 'bark';
  label: string;
  icon?: React.ReactNode;
}[] = [
  { value: 'auto', label: 'Auto' },
  { value: 'leaf', label: 'Leaf', icon: <LeafIcon size={15} /> },
  { value: 'flower', label: 'Flower', icon: <FlowerIcon size={15} /> },
  { value: 'fruit', label: 'Fruit' },
  { value: 'bark', label: 'Bark' },
];

function ObservationConfirmContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queueIdParam = searchParams.get('queueId');
  const { authState } = useAuth();
  const { observationState, observationMethods } = useObservation();
  const { locationState, requestLocation } = useLocation();
  const { enqueueSpecimen, updateSpecimen, isAvailable } = useSpecimenQueue();
  const isOnline = useOnlineStatus();

  const [leafletModule, setLeafletModule] = useState<typeof import('leaflet') | null>(null);
  const [editingLocation, setEditingLocation] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const [isLoadingQueueItem, setIsLoadingQueueItem] = useState<boolean>(Boolean(queueIdParam));
  const [isSavingToSatchel, setIsSavingToSatchel] = useState<boolean>(false);
  const [satchelError, setSatchelError] = useState<string | null>(null);

  // Load specimen from IndexedDB when opened via /observation/confirm?queueId=<id>
  useEffect(() => {
    if (!queueIdParam) {
      setIsLoadingQueueItem(false);
      return;
    }
    if (authState.isLoading || !authState.userToken) return;

    let cancelled = false;
    setIsLoadingQueueItem(true);

    const loadQueued = async () => {
      try {
        const record = await getSpecimen(queueIdParam);
        if (cancelled) return;
        if (!record) {
          router.replace('/queue');
          return;
        }
        const base64 = await blobToBase64(record.imageBlob);
        if (cancelled) return;
        observationMethods.loadQueuedObservation({
          queueId: record.id,
          image: base64,
          datetime: record.datetime,
          location: record.location,
          type: record.type,
          organ:
            record.type === 'plant' && record.organ === 'whole'
              ? 'auto'
              : record.organ,
          data: null,
        });
      } catch {
        if (!cancelled) {
          router.replace('/queue');
        }
      } finally {
        if (!cancelled) {
          setIsLoadingQueueItem(false);
        }
      }
    };

    loadQueued();

    return () => {
      cancelled = true;
    };
  }, [queueIdParam, authState.isLoading, authState.userToken, observationMethods, router]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (queueIdParam || isLoadingQueueItem) return;

    if (!observationState.draftHydrated) return;

    if (!observationState.image) {
      router.replace('/camera');
      return;
    }
  }, [
    authState.isLoading,
    authState.userToken,
    queueIdParam,
    isLoadingQueueItem,
    observationState.draftHydrated,
    observationState.image,
    router,
  ]);

  useEffect(() => {
    let cancelled = false;
    loadLeaflet().then((L) => {
      if (!cancelled) {
        setLeafletModule(L);
      }
    });

    return () => {
      cancelled = true;
    };
  }, []);

  const markerIcon = useMemo(() => {
    if (!leafletModule) return undefined;
    const color = SPECIES_TYPE_TO_COLOR[observationState.type] || '#7a1f1f';
    return createArchivalMarkerIcon(leafletModule, color);
  }, [leafletModule, observationState.type]);

  if (authState.isLoading || !authState.userToken) return null;

  if (isLoadingQueueItem || (!queueIdParam && !observationState.draftHydrated)) {
    return (
      <div className="page-background min-h-screen flex items-center justify-center p-6">
        <LoadingSpinner size="lg" label="Opening specimen..." />
      </div>
    );
  }

  if (!observationState.image) return null;

  const effectiveQueueId = queueIdParam || observationState.queueId;

  const hasLocation =
    observationState.location != null &&
    observationState.location.latitude != null &&
    observationState.location.longitude != null;
  const leafletReady = leafletModule !== null;
  const showPicker = leafletReady && (!hasLocation || editingLocation);

  const defaultCenter: [number, number] = hasLocation
    ? [observationState.location!.latitude, observationState.location!.longitude]
    : locationState.location
      ? [locationState.location.latitude, locationState.location.longitude]
      : [48.85, 2.35];

  const handleConfirm = async () => {
    if (!hasLocation) return;
    if (effectiveQueueId) {
      await updateSpecimen(effectiveQueueId, {
        type: observationState.type,
        organ:
          observationState.type === 'plant'
            ? normalizeSpecimenOrgan(observationState.organ)
            : 'whole',
        location: observationState.location,
        datetime: observationState.datetime || new Date().toISOString(),
        status: 'pending',
        errorMessage: undefined,
      }).catch(() => {});
    }
    router.push('/observation/select');
  };

  const handleSaveToSatchel = async () => {
    if (!observationState.image || isSavingToSatchel) return;
    setSatchelError(null);
    setIsSavingToSatchel(true);

    try {
      const normalizedOrgan =
        observationState.type === 'plant'
          ? normalizeSpecimenOrgan(observationState.organ)
          : 'whole';
      const datetime = observationState.datetime || new Date().toISOString();

      if (effectiveQueueId) {
        await updateSpecimen(effectiveQueueId, {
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

      observationMethods.clearObservation();
      router.push('/queue');
    } catch (err) {
      setSatchelError(
        err instanceof Error
          ? err.message
          : 'Could not save this specimen to your Field Satchel.'
      );
      setIsSavingToSatchel(false);
    }
  };

  const handleMapClick = (lat: number, lng: number) => {
    setGpsError(null);
    observationMethods.setObservationLocation({ latitude: lat, longitude: lng });
    setEditingLocation(false);
  };

  const handleUseCurrentGps = async () => {
    setGpsError(null);
    const coords = await requestLocation();
    if (coords) {
      observationMethods.setObservationLocation(coords);
      setEditingLocation(false);
    } else {
      setGpsError('Could not retrieve current GPS location. Tap the map to pin it manually.');
    }
  };

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar
        onBack={() => {
          observationMethods.clearObservation();
          if (effectiveQueueId) {
            router.push('/queue');
          } else {
            router.back();
          }
        }}
        title={effectiveQueueId ? 'Satchel specimen' : 'New observation'}
      />

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.38, ease: EASE_FOLIO }}
        className="max-w-md mx-auto px-5 pt-2 space-y-6"
      >
        {!isOnline && (
          <div
            role="status"
            className="folio-card rounded-lg px-3.5 py-2.5 flex items-center gap-2.5 border-ochre/35"
          >
            <span
              className="w-2 h-2 rounded-full bg-ochre flex-shrink-0"
              aria-hidden="true"
            />
            <p className="font-garamond text-sm text-ink-soft leading-snug">
              You are offline. Save this specimen to your Field Satchel and identify it when signal returns.
            </p>
          </div>
        )}

        {observationState.image && (
          <div className="folio-plate rounded-xl p-2.5">
            <div className="w-full h-72 relative rounded-lg overflow-hidden">
              <Image
                src={`data:image/jpeg;base64,${observationState.image}`}
                alt="Captured photo"
                fill
                className="object-cover"
              />
            </div>
          </div>
        )}

        <section>
          <h2 className="text-xl font-old-standard text-center text-ink mb-3">
            What did you photograph?
          </h2>

          <div className="grid grid-cols-2 gap-2.5 mb-3">
            <TypeButton
              icon={<BirdIcon size={17} />}
              label="Bird"
              selected={observationState.type === 'bird'}
              onClick={() => observationMethods.setObservationTypeOrOrgan('bird')}
            />
            <TypeButton
              icon={<InsectIcon size={17} />}
              label="Insect / Spider"
              selected={observationState.type === 'insect'}
              onClick={() => observationMethods.setObservationTypeOrOrgan('insect')}
            />
          </div>

          <p className="text-xs font-old-standard uppercase tracking-[0.2em] text-ink-muted text-center mb-2">
            Plant specimen
          </p>
          <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
            {PLANT_ORGANS.map((organ) => {
              const selected =
                observationState.type === 'plant' &&
                (observationState.organ === organ.value ||
                  (organ.value === 'auto' && observationState.organ === 'whole'));
              return (
                <TypeButton
                  key={organ.value}
                  icon={organ.icon}
                  label={organ.label}
                  compact
                  selected={selected}
                  onClick={() => observationMethods.setObservationTypeOrOrgan(organ.value)}
                />
              );
            })}
          </div>
        </section>

        <section className="folio-card rounded-xl p-4">
          <div className="flex items-center justify-between gap-2 mb-2.5 flex-wrap">
            <h3 className="text-base font-old-standard text-ink flex items-center gap-1.5">
              <MapPinIcon size={15} className="text-oxblood" />
              <span>Location</span>
            </h3>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleUseCurrentGps}
                disabled={locationState.isLoading}
                className="inline-flex items-center gap-1.5 text-sm font-garamond text-prussian hover:underline underline-offset-2 disabled:opacity-50"
              >
                {locationState.isLoading && (
                  <span className="w-3 h-3 rounded-full border border-prussian border-t-transparent animate-spin" />
                )}
                <span>{locationState.isLoading ? 'Locating...' : 'Use current GPS'}</span>
              </button>
              {hasLocation && !showPicker && leafletReady && (
                <button
                  type="button"
                  onClick={() => setEditingLocation(true)}
                  className="text-sm font-garamond text-oxblood hover:underline underline-offset-2"
                >
                  Edit
                </button>
              )}
              {editingLocation && (
                <button
                  type="button"
                  onClick={() => setEditingLocation(false)}
                  className="text-sm font-garamond text-ink-muted hover:text-ink"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>

          {gpsError && (
            <p role="alert" className="text-xs font-garamond italic text-madder mb-2">
              {gpsError}
            </p>
          )}

          {!isOnline && !hasLocation && (
            <p className="text-xs font-garamond italic text-ink-muted mb-2.5">
              Map tiles may be unavailable offline. You can save without coordinates now and pin the spot later.
            </p>
          )}

          {showPicker ? (
            <div>
              <p className="text-sm font-garamond italic text-ink-soft mb-2.5">
                Tap the map to pin where you spotted this specimen, or use your current GPS.
              </p>
              <div className="w-full h-56 rounded-lg overflow-hidden border border-ink/15">
                <MapContainer
                  center={defaultCenter}
                  zoom={13}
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
                  <MapClickHandler onClick={handleMapClick} />
                  {hasLocation && markerIcon && (
                    <Marker
                      position={[
                        observationState.location!.latitude,
                        observationState.location!.longitude,
                      ]}
                      icon={markerIcon}
                    />
                  )}
                </MapContainer>
              </div>
            </div>
          ) : hasLocation && leafletReady ? (
            <div>
              <div className="w-full h-40 rounded-lg overflow-hidden border border-ink/15 bg-vellum-deep">
                <MapContainer
                  key={`${observationState.location!.latitude},${observationState.location!.longitude}`}
                  center={[
                    observationState.location!.latitude,
                    observationState.location!.longitude,
                  ]}
                  zoom={14}
                  scrollWheelZoom={false}
                  dragging={false}
                  zoomControl={false}
                  attributionControl={true}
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
                  {markerIcon && (
                    <Marker
                      position={[
                        observationState.location!.latitude,
                        observationState.location!.longitude,
                      ]}
                      icon={markerIcon}
                    />
                  )}
                </MapContainer>
              </div>
              <p className="text-center text-xs font-garamond text-ink-muted mt-2 tabular-nums">
                {formatCoordinates(
                  observationState.location!.latitude,
                  observationState.location!.longitude
                )}
              </p>
            </div>
          ) : (
            <p className="text-center text-sm font-garamond italic text-ink-muted py-4">
              Loading map...
            </p>
          )}
        </section>

        {satchelError && (
          <div
            role="alert"
            className="folio-card rounded-lg px-4 py-3 border-madder/40"
          >
            <p className="font-garamond text-sm text-madder leading-snug">
              {satchelError}
            </p>
          </div>
        )}

        <div className="pt-1 space-y-2.5">
          {!isOnline ? (
            <>
              <button
                type="button"
                onClick={handleSaveToSatchel}
                disabled={isSavingToSatchel || !isAvailable}
                className="btn-primary text-lg py-3.5 w-full"
              >
                {isSavingToSatchel
                  ? 'Saving to satchel...'
                  : 'Save to Field Satchel'}
              </button>
              {!isAvailable && (
                <p className="text-center text-xs font-garamond italic text-madder">
                  Offline storage is unavailable in this browser session.
                </p>
              )}
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={handleConfirm}
                disabled={!hasLocation || isSavingToSatchel}
                className="btn-primary text-lg py-3.5 w-full"
              >
                Identify specimen
              </button>
              {isAvailable && (
                <button
                  type="button"
                  onClick={handleSaveToSatchel}
                  disabled={isSavingToSatchel}
                  className="btn-secondary text-base py-2.5 w-full"
                >
                  {isSavingToSatchel
                    ? 'Saving...'
                    : effectiveQueueId
                      ? 'Save changes to Field Satchel'
                      : 'Save for later'}
                </button>
              )}
            </>
          )}
        </div>
      </motion.div>
    </div>
  );
}

export default function ObservationConfirmPage() {
  return (
    <Suspense
      fallback={
        <div className="page-background min-h-screen flex items-center justify-center p-6">
          <LoadingSpinner size="lg" label="Opening specimen..." />
        </div>
      }
    >
      <ObservationConfirmContent />
    </Suspense>
  );
}
