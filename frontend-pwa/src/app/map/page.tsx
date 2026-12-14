'use client';

import { useEffect, useState, useMemo, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useAuth } from '@/contexts/AuthContext';
import { useLocation } from '@/contexts/LocationContext';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import {
  createArchivalMarkerIcon,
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

interface ChangeViewProps {
  center: [number, number] | null;
  zoom: number;
  recenterToken: number;
}

const ChangeView = dynamic(
  () =>
    import('react-leaflet').then((mod) => {
      const { useMap } = mod;
      function ChangeViewInner({ center, zoom, recenterToken }: ChangeViewProps) {
        const map = useMap();
        const hasCenteredRef = useRef(false);
        const lastRecenterRef = useRef(0);

        useEffect(() => {
          if (!center) return;
          if (!hasCenteredRef.current) {
            hasCenteredRef.current = true;
            map.setView(center, zoom);
          }
        }, [center, zoom, map]);

        useEffect(() => {
          if (!center) return;
          if (recenterToken > lastRecenterRef.current) {
            lastRecenterRef.current = recenterToken;
            hasCenteredRef.current = true;
            map.flyTo(center, Math.max(map.getZoom(), 12), { duration: 0.6 });
          }
        }, [center, recenterToken, map]);

        return null;
      }
      ChangeViewInner.displayName = 'ChangeView';
      return ChangeViewInner;
    }),
  { ssr: false }
);

type SpeciesType = 'bird' | 'plant' | 'insect';

interface Observation {
  id: number;
  type: SpeciesType;
  species: number;
  species_display_name: string;
  datetime: string;
  image: string;
  location: {
    latitude: number;
    longitude: number;
  } | null;
}

const LEGEND_ITEMS: { type: SpeciesType; label: string; dotClass: string }[] = [
  { type: 'bird', label: 'Birds', dotClass: 'bg-prussian' },
  { type: 'plant', label: 'Plants', dotClass: 'bg-verdigris' },
  { type: 'insect', label: 'Insects', dotClass: 'bg-ochre' },
];

function formatDate(datetime: string): string {
  const dateObj = new Date(datetime);
  const day = dateObj.getDate();
  const month = dateObj.toLocaleString('default', { month: 'long' });
  const year = dateObj.getFullYear();

  const nthNumber = (number: number): string => {
    if (number > 3 && number < 21) return 'th';
    switch (number % 10) {
      case 1: return 'st';
      case 2: return 'nd';
      case 3: return 'rd';
      default: return 'th';
    }
  };

  return `${day}${nthNumber(day)} of ${month} ${year - 200}`;
}

export default function MapPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { locationState, requestLocation } = useLocation();
  const [observations, setObservations] = useState<Observation[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [leafletModule, setLeafletModule] = useState<typeof import('leaflet') | null>(null);
  const [activeTypes, setActiveTypes] = useState<Record<SpeciesType, boolean>>({
    bird: true,
    plant: true,
    insect: true,
  });
  const [recenterToken, setRecenterToken] = useState(0);
  const [pendingRecenter, setPendingRecenter] = useState(false);

  const markerIcons = useMemo(() => {
    if (!leafletModule) return null;
    return {
      bird: createArchivalMarkerIcon(leafletModule, SPECIES_TYPE_TO_COLOR.bird),
      plant: createArchivalMarkerIcon(leafletModule, SPECIES_TYPE_TO_COLOR.plant),
      insect: createArchivalMarkerIcon(leafletModule, SPECIES_TYPE_TO_COLOR.insect),
      fallback: createArchivalMarkerIcon(leafletModule, '#4d3b2c'),
    };
  }, [leafletModule]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    let cancelled = false;

    requestLocation();

    const fetchObservations = async () => {
      try {
        const response = await api.get(endpoints.observations.all);
        if (!cancelled) {
          setObservations(response.data);
        }
      } catch (error) {
        console.error('Failed to fetch observations:', error);
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    fetchObservations();

    loadLeaflet().then((L) => {
      if (!cancelled) {
        setLeafletModule(L);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [authState.isLoading, authState.userToken, router, requestLocation]);

  const userLat = locationState.location?.latitude ?? null;
  const userLng = locationState.location?.longitude ?? null;

  const userLocation = useMemo<[number, number] | null>(() => {
    if (userLat == null || userLng == null) return null;
    return [userLat, userLng];
  }, [userLat, userLng]);

  useEffect(() => {
    if (pendingRecenter && userLocation) {
      setRecenterToken((t) => t + 1);
      setPendingRecenter(false);
    }
  }, [pendingRecenter, userLocation]);

  const toggleType = useCallback((type: SpeciesType) => {
    setActiveTypes((prev) => ({ ...prev, [type]: !prev[type] }));
  }, []);

  const handleRecenter = useCallback(async () => {
    if (userLocation) {
      setRecenterToken((t) => t + 1);
      requestLocation();
    } else {
      setPendingRecenter(true);
      const coords = await requestLocation();
      if (!coords) {
        setPendingRecenter(false);
      }
    }
  }, [userLocation, requestLocation]);

  const validObservations = useMemo(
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

  const visibleObservations = useMemo(
    () => validObservations.filter((obs) => activeTypes[obs.type] ?? true),
    [validObservations, activeTypes]
  );

  const initialCenter = useMemo<[number, number]>(() => {
    if (userLocation) return userLocation;
    if (validObservations.length > 0) {
      return [validObservations[0].location!.latitude, validObservations[0].location!.longitude];
    }
    return [48.8566, 2.3522];
  }, [userLocation, validObservations]);

  if (authState.isLoading || !authState.userToken) return null;

  return (
    <div className="page-background min-h-screen">
      <div className="relative h-screen">
        <TopBar
          floating
          onBack={() => router.back()}
          className="z-[1000]"
          rightSlot={
            isLoading ? (
              <div className="btn-pill-nav text-sm">
                <span className="w-3.5 h-3.5 rounded-full border-2 border-oxblood border-t-transparent animate-spin" />
                <span>Loading...</span>
              </div>
            ) : (
              <div
                className="btn-pill-nav text-xs gap-1.5 px-2 py-1"
                role="group"
                aria-label="Filter observations by category"
              >
                {LEGEND_ITEMS.map(({ type, label, dotClass }) => {
                  const active = activeTypes[type];
                  return (
                    <button
                      key={type}
                      type="button"
                      onClick={() => toggleType(type)}
                      aria-pressed={active}
                      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full transition-all ${
                        active
                          ? 'bg-ink/10 text-ink font-medium'
                          : 'text-ink-muted/60 line-through opacity-60 hover:opacity-85'
                      }`}
                    >
                      <span className={`w-2 h-2 rounded-full ${dotClass}`} aria-hidden="true" />
                      <span>{label}</span>
                    </button>
                  );
                })}
              </div>
            )
          }
        />

        {leafletModule && markerIcons && (
          <MapContainer
            center={initialCenter}
            zoom={10}
            scrollWheelZoom={true}
            className="h-full w-full"
          >
            <ChangeView center={userLocation} zoom={10} recenterToken={recenterToken} />
            <TileLayer
              className="archival-map-tiles"
              attribution={MAP_TILE_ATTRIBUTION}
              url={MAP_TILE_URL}
              subdomains={MAP_TILE_SUBDOMAINS}
              maxZoom={MAP_TILE_MAX_ZOOM}
              crossOrigin={MAP_TILE_CROSS_ORIGIN}
              referrerPolicy={MAP_TILE_REFERRER_POLICY}
            />
            {visibleObservations.map((obs) => {
              const imgUrl = resolveMediaUrl(obs.image);
              return (
                <Marker
                  key={obs.id}
                  position={[obs.location!.latitude, obs.location!.longitude]}
                  icon={markerIcons[obs.type] || markerIcons.fallback}
                >
                  <Popup>
                    <div className="flex flex-col items-center p-1" style={{ minWidth: '132px' }}>
                      {imgUrl && (
                        <div className="w-24 h-24 mb-2 rounded-md overflow-hidden border border-ink/15">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={imgUrl}
                            alt={obs.species_display_name}
                            className="w-full h-full object-cover"
                          />
                        </div>
                      )}
                      <Link
                        href={`/species/detail?id=${obs.species}`}
                        className="font-garamond font-semibold text-base text-oxblood hover:underline text-center leading-tight"
                      >
                        {obs.species_display_name}
                      </Link>
                      <span className="text-xs font-garamond italic text-ink-muted mt-1">
                        {formatDate(obs.datetime)}
                      </span>
                    </div>
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>
        )}

        {/* Recenter on user GPS button */}
        <button
          type="button"
          onClick={handleRecenter}
          disabled={locationState.isLoading}
          aria-label="Recenter map on my location"
          title="Recenter on me"
          className="absolute right-4 z-[1000] btn-pill-nav px-3 py-2 text-xs font-garamond shadow-folio disabled:opacity-60"
          style={{ bottom: 'max(env(safe-area-inset-bottom, 24px), 24px)' }}
        >
          {locationState.isLoading ? (
            <span className="w-4 h-4 rounded-full border-2 border-oxblood border-t-transparent animate-spin" />
          ) : (
            <svg
              className="w-4 h-4 text-oxblood"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="3" />
              <circle cx="12" cy="12" r="7" />
              <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
            </svg>
          )}
          <span>Recenter</span>
        </button>
      </div>
    </div>
  );
}
