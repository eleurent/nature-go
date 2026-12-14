'use client';

import { useEffect, useState, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import dynamic from 'next/dynamic';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useLocation } from '@/contexts/LocationContext';
import TopBar from '@/components/ui/TopBar';
import { BirdIcon, FlowerIcon, InsectIcon, LeafIcon, MapPinIcon } from '@/components/ui/ArchivalIcons';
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

const PLANT_ORGANS: { value: 'auto' | 'leaf' | 'flower' | 'fruit' | 'bark'; label: string; icon?: React.ReactNode }[] = [
  { value: 'auto', label: 'Auto' },
  { value: 'leaf', label: 'Leaf', icon: <LeafIcon size={15} /> },
  { value: 'flower', label: 'Flower', icon: <FlowerIcon size={15} /> },
  { value: 'fruit', label: 'Fruit' },
  { value: 'bark', label: 'Bark' },
];

export default function ObservationConfirmPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationState, observationMethods } = useObservation();
  const { locationState, requestLocation } = useLocation();
  const [leafletModule, setLeafletModule] = useState<typeof import('leaflet') | null>(null);
  const [editingLocation, setEditingLocation] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    if (!observationState.image) {
      router.replace('/camera');
      return;
    }

    let cancelled = false;
    loadLeaflet().then((L) => {
      if (!cancelled) {
        setLeafletModule(L);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [authState.isLoading, authState.userToken, observationState.image, router]);

  const markerIcon = useMemo(() => {
    if (!leafletModule) return undefined;
    const color = SPECIES_TYPE_TO_COLOR[observationState.type] || '#7a1f1f';
    return createArchivalMarkerIcon(leafletModule, color);
  }, [leafletModule, observationState.type]);

  if (authState.isLoading || !authState.userToken || !observationState.image) return null;

  const handleConfirm = () => {
    router.push('/observation/select');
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

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar
        onBack={() => {
          observationMethods.clearObservation();
          router.back();
        }}
        title="New observation"
      />

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.38, ease: EASE_FOLIO }}
        className="max-w-md mx-auto px-5 pt-2 space-y-6"
      >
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
              label="Insect"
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

        <div className="pt-1">
          <button
            type="button"
            onClick={handleConfirm}
            disabled={!hasLocation}
            className="btn-primary text-lg py-3.5 w-full"
          >
            Identify specimen
          </button>
        </div>
      </motion.div>
    </div>
  );
}
