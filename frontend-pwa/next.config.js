const defaultRuntimeCaching = require('next-pwa/cache');

const apiNoCache = [
  {
    urlPattern: ({ url }) => url.pathname.startsWith('/api/'),
    handler: 'NetworkOnly',
  },
];

const mapTileCaching = [
  {
    urlPattern:
      /^https:\/\/server\.arcgisonline\.com\/ArcGIS\/rest\/services\/World_Topo_Map\/MapServer\/tile\/.*/i,
    handler: 'CacheFirst',
    options: {
      cacheName: 'map-tiles-v2',
      cacheableResponse: {
        statuses: [200],
      },
      expiration: {
        maxEntries: 256,
        maxAgeSeconds: 7 * 24 * 60 * 60, // 7 days
      },
    },
  },
  {
    urlPattern: /^https:\/\/(?:[a-c]\.)?tile\.openstreetmap\.org\/.*/i,
    handler: 'NetworkOnly',
  },
];

const safeDefaultRuntimeCaching = defaultRuntimeCaching.filter(
  (entry) => entry?.options?.cacheName !== 'apis'
);

const withPWA = require('next-pwa')({
  dest: 'public',
  register: true,
  skipWaiting: true,
  disable: process.env.NODE_ENV === 'development',
  buildExcludes: [
    /app-build-manifest\.json$/,
    /middleware-manifest\.json$/,
    /dynamic-css-manifest\.json$/,
    /next-font-manifest\.json$/,
  ],
  publicExcludes: [
    '!noprecache/**/*',
    '!images/avatars/**/*',
    '!images/poster-icons/**/*',
    '!icons/icon-512*.png',
  ],
  runtimeCaching: [...apiNoCache, ...mapTileCaching, ...safeDefaultRuntimeCaching],
});

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',

  trailingSlash: true,
  reactStrictMode: true,
  images: {
    unoptimized: true,
    remotePatterns: [
      {
        protocol: 'http',
        hostname: 'localhost',
      },
      {
        protocol: 'https',
        hostname: '**',
      },
    ],
  },
};

module.exports = withPWA(nextConfig);
