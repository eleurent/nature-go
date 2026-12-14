import 'leaflet/dist/leaflet.css';
import type * as Leaflet from 'leaflet';

export const MAP_TILE_URL =
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}';

// Kept for TileLayer compatibility (unused since MAP_TILE_URL has no {s} placeholder).
export const MAP_TILE_SUBDOMAINS = 'abc';

export const MAP_TILE_ATTRIBUTION =
  'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Esri, USGS, NOAA, Garmin, OpenStreetMap contributors';

export const MAP_TILE_MAX_ZOOM = 19;

export const MAP_TILE_CROSS_ORIGIN = 'anonymous' as const;

export const MAP_TILE_REFERRER_POLICY =
  'strict-origin-when-cross-origin' as const;

// Natural pigments: Prussian blue for birds, Botanical verdigris for plants, Ochre for insects
export const SPECIES_TYPE_TO_COLOR: Record<string, string> = {
  bird: '#244b6e',
  plant: '#2d5c42',
  insect: '#9b6a20',
};

export const DEFAULT_MARKER_COLOR = '#7a1f1f';

export function createArchivalMarkerIcon(
  L: typeof Leaflet,
  color: string = DEFAULT_MARKER_COLOR
): Leaflet.DivIcon {
  return L.divIcon({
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
    iconSize: [22, 22],
    iconAnchor: [11, 22],
    popupAnchor: [0, -24],
  });
}

export function formatCoordinates(lat: number, lng: number): string {
  const latHem = lat >= 0 ? 'N' : 'S';
  const lngHem = lng >= 0 ? 'E' : 'W';
  return `${Math.abs(lat).toFixed(4)}° ${latHem}, ${Math.abs(lng).toFixed(4)}° ${lngHem}`;
}

export async function loadLeaflet(): Promise<typeof Leaflet> {
  const mod = await import('leaflet');
  return (mod.default ?? mod) as typeof Leaflet;
}
