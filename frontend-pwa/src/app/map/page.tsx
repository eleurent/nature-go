'use client';

import { useEffect, useState, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useAuth } from '@/contexts/AuthContext';
import { useLocation } from '@/contexts/LocationContext';
import { api, endpoints } from '@/lib/api';
import {
  MAP_TILE_ATTRIBUTION,
  MAP_TILE_CROSS_ORIGIN,
  MAP_TILE_MAX_ZOOM,
  MAP_TILE_REFERRER_POLICY,
  MAP_TILE_SUBDOMAINS,
  MAP_TILE_URL,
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

const ChangeView = dynamic(
  () =>
    import('react-leaflet').then((mod) => {
      const { useMap } = mod;
      function ChangeViewInner({ center, zoom }: { center: [number, number]; zoom: number }) {
        const map = useMap();
        useEffect(() => {
          map.setView(center, zoom);
        }, [center, zoom, map]);
        return null;
      }
      ChangeViewInner.displayName = 'ChangeView';
      return ChangeViewInner;
    }),
  { ssr: false }
);

interface Observation {
  id: number;
  type: 'bird' | 'plant' | 'insect';
  species: number;
  species_display_name: string;
  datetime: string;
  image: string;
  location: {
    latitude: number;
    longitude: number;
  } | null;
}

// Natural pigments: Prussian blue for birds, Botanical verdigris for plants, Ochre for insects
const SPECIES_TYPE_TO_COLOR: Record<string, string> = {
  bird: '#244b6e',
  plant: '#2d5c42',
  insect: '#9b6a20',
};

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
  const { locationState } = useLocation();
  const [observations, setObservations] = useState<Observation[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [leafletLoaded, setLeafletLoaded] = useState(false);
  const [leafletModule, setLeafletModule] = useState<typeof import('leaflet') | null>(null);

  const createColoredIcon = useMemo(() => {
    if (!leafletModule) return () => undefined;
    return (color: string) => {
      return leafletModule.divIcon({
        className: 'custom-marker',
        html: `<div style="
          background-color: ${color};
          width: 22px;
          height: 22px;
          border-radius: 50% 50% 50% 0;
          transform: rotate(-45deg);
          border: 2px solid #fdf9f0;
          box-shadow: 0 3px 8px rgba(36,25,17,0.38);
        "></div>`,
        iconSize: [22, 22] as [number, number],
        iconAnchor: [11, 22] as [number, number],
        popupAnchor: [0, -24] as [number, number],
      });
    };
  }, [leafletModule]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    const fetchObservations = async () => {
      try {
        const response = await api.get(endpoints.observations.all);
        setObservations(response.data);
      } catch (error) {
        console.error('Failed to fetch observations:', error);
      } finally {
        setIsLoading(false);
      }
    };

    fetchObservations();

    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
    link.onload = () => setLeafletLoaded(true);
    document.head.appendChild(link);

    import('leaflet').then((L) => {
      setLeafletModule(L);
    });

    return () => {
      if (document.head.contains(link)) {
        document.head.removeChild(link);
      }
    };
  }, [authState.isLoading, authState.userToken]); // eslint-disable-line react-hooks/exhaustive-deps

  if (authState.isLoading || !authState.userToken) return null;

  const validObservations = observations.filter(
    (obs) => obs.location?.latitude && obs.location?.longitude
  );

  const userLocation: [number, number] | null = locationState.location
    ? [locationState.location.latitude, locationState.location.longitude]
    : null;

  const defaultCenter: [number, number] = userLocation
    ? userLocation
    : validObservations.length > 0
      ? [validObservations[0].location!.latitude, validObservations[0].location!.longitude]
      : [48.8566, 2.3522];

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
              <div className="btn-pill-nav text-xs gap-3">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-prussian" />
                  Birds
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-verdigris" />
                  Plants
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-ochre" />
                  Insects
                </span>
              </div>
            )
          }
        />

        {leafletLoaded && leafletModule && (
          <MapContainer
            center={defaultCenter}
            zoom={10}
            scrollWheelZoom={true}
            className="h-full w-full"
          >
            {userLocation && <ChangeView center={userLocation} zoom={10} />}
            <TileLayer
              className="archival-map-tiles"
              attribution={MAP_TILE_ATTRIBUTION}
              url={MAP_TILE_URL}
              subdomains={MAP_TILE_SUBDOMAINS}
              maxZoom={MAP_TILE_MAX_ZOOM}
              crossOrigin={MAP_TILE_CROSS_ORIGIN}
              referrerPolicy={MAP_TILE_REFERRER_POLICY}
            />
            {validObservations.map((obs) => (
              <Marker
                key={obs.id}
                position={[obs.location!.latitude, obs.location!.longitude]}
                icon={createColoredIcon(SPECIES_TYPE_TO_COLOR[obs.type] || '#4d3b2c')}
              >
                <Popup>
                  <div className="flex flex-col items-center p-1" style={{ minWidth: '132px' }}>
                    {obs.image && (
                      <div className="w-24 h-24 mb-2 rounded-md overflow-hidden border border-ink/15">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={obs.image.replace('http://localhost/', process.env.NEXT_PUBLIC_API_URL || '/')}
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
            ))}
          </MapContainer>
        )}
      </div>
    </div>
  );
}
