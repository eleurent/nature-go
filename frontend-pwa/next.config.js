const defaultRuntimeCaching = require('next-pwa/cache');

const mapTileCaching = [
  {
    urlPattern: /^https:\/\/[a-d]\.basemaps\.cartocdn\.com\/.*/i,
    handler: 'CacheFirst',
    options: {
      cacheName: 'map-tiles',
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

const withPWA = require('next-pwa')({
  dest: 'public',
  register: true,
  skipWaiting: true,
  disable: process.env.NODE_ENV === 'development',
  runtimeCaching: [...mapTileCaching, ...defaultRuntimeCaching],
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
