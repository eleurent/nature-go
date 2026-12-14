'use client';

import { useEffect, useState } from 'react';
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
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_CROSS_ORIGIN,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_REFERRER_POLICY,
  MAP_TILE_SUBDOMAINS,
  MAP_TILE_URL,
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
  icon: React.ReactNode;
  label: string;
  selected: boolean;
  onClick: () => void;
}

function TypeButton({ icon, label, selected, onClick }: TypeButtonProps) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.96 }}
      transition={SPRING_TACTILE}
      onClick={onClick}
      aria-pressed={selected}
      className={`flex-1 flex items-center justify-center gap-2 px-3.5 py-2.5 rounded-lg border font-garamond text-base transition-all ${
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

export default function ObservationConfirmPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationState, observationMethods } = useObservation();
  const { locationState } = useLocation();
  const [leafletLoaded, setLeafletLoaded] = useState(false);
  const [editingLocation, setEditingLocation] = useState(false);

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
  }, [authState.isLoading, authState.userToken, observationState.image, router]);

  if (authState.isLoading || !authState.userToken || !observationState.image) return null;

  const handleConfirm = () => {
    router.push('/observation/select');
  };

  const handleMapClick = (lat: number, lng: number) => {
    observationMethods.setObservationLocation({ latitude: lat, longitude: lng });
    setEditingLocation(false);
  };

  const hasLocation = observationState.location != null;
  const showPicker = leafletLoaded && (!hasLocation || editingLocation);

  const defaultCenter: [number, number] = observationState.location
    ? [observationState.location.latitude, observationState.location.longitude]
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

          <div className="grid grid-cols-2 sm:flex gap-2.5">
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
            <TypeButton
              icon={<LeafIcon size={17} />}
              label="Leaf"
              selected={observationState.organ === 'leaf'}
              onClick={() => observationMethods.setObservationTypeOrOrgan('leaf')}
            />
            <TypeButton
              icon={<FlowerIcon size={17} />}
              label="Flower"
              selected={observationState.organ === 'flower'}
              onClick={() => observationMethods.setObservationTypeOrOrgan('flower')}
            />
          </div>
        </section>

        <section className="folio-card rounded-xl p-4">
          <div className="flex items-center justify-between mb-2.5">
            <h3 className="text-base font-old-standard text-ink flex items-center gap-1.5">
              <MapPinIcon size={15} className="text-oxblood" />
              <span>Location</span>
            </h3>
            {hasLocation && !showPicker && leafletLoaded && (
              <button
                type="button"
                onClick={() => setEditingLocation(true)}
                className="text-sm font-garamond text-oxblood hover:underline underline-offset-2"
              >
                Edit location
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

          {showPicker ? (
            <div>
              <p className="text-sm font-garamond italic text-ink-soft mb-2.5">
                Tap the map to pin where you spotted this specimen.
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
                  {observationState.location && (
                    <Marker
                      position={[
                        observationState.location.latitude,
                        observationState.location.longitude,
                      ]}
                    />
                  )}
                </MapContainer>
              </div>
            </div>
          ) : hasLocation && leafletLoaded ? (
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
                  <Marker
                    position={[
                      observationState.location!.latitude,
                      observationState.location!.longitude,
                    ]}
                  />
                </MapContainer>
              </div>
              <p className="text-center text-xs font-garamond text-ink-muted mt-2 tabular-nums">
                {observationState.location!.latitude.toFixed(4)}° N, {observationState.location!.longitude.toFixed(4)}° E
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
