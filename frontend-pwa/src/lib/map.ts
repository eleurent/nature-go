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
