'use client';

import axios from 'axios';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import { getCurrentLanguage, translate } from '@/lib/i18nCore';

export const GUIDE_CACHE_DB_NAME = 'nature_go_guide_cache_v1';
export const GUIDE_CACHE_DB_VERSION = 1;
export const GUIDE_MEDIA_CACHE_NAME = 'nature-go-guide-media-v1';

const STORE_SPECIES_LISTS = 'speciesLists';
const STORE_SPECIES_DETAILS = 'speciesDetails';
const STORE_SPECIES_OBSERVATIONS = 'speciesObservations';
const STORE_META = 'meta';

const META_SUMMARY_KEY = 'summary';
const SPECIES_CATEGORIES = ['plant', 'bird', 'insect'] as const;
const SYNC_CONCURRENCY = 4;

export type SpeciesCategory = (typeof SPECIES_CATEGORIES)[number];

export interface CachedSpeciesListItem {
  id: number;
  display_name: string;
  scientificNameWithoutAuthor?: string;
  illustration_url: string | null;
  rarity: string;
}

export interface CachedSpeciesDetail {
  id: number;
  type: string;
  display_name: string;
  scientificNameWithoutAuthor: string;
  illustration_url: string;
  illustration_transparent: string | null;
  has_user_illustration?: boolean;
  user_illustration_observation_id?: number | null;
  rarity: string;
  rarity_reason?: string;
  is_vagrant?: boolean;
  descriptions: string[];
  audio_description: string | null;
}

export interface CachedExtraPhoto {
  id: number;
  image: string;
  organ?: string;
}

export interface CachedIdentificationCandidate {
  confidence: number;
  species: {
    id: number;
    display_name?: string;
    commonNames?: string[];
    scientificNameWithoutAuthor: string;
    type?: string;
    illustration_url?: string | null;
  };
}

export interface CachedObservation {
  id: number;
  image: string;
  type?: string;
  organ?: string;
  species?: number | null;
  species_display_name?: string;
  datetime: string;
  location: { latitude: number; longitude: number } | null;
  rarity?: string;
  rarity_reason?: string;
  is_vagrant?: boolean;
  extra_photos?: CachedExtraPhoto[];
  identification_response?: {
    results?: CachedIdentificationCandidate[];
  } | null;
}

export interface OfflineCacheMeta {
  lastSyncedAt: number;
  speciesCount: number;
  mediaCount: number;
}

export interface OfflineSyncProgress {
  phase: 'lists' | 'species' | 'done';
  completed: number;
  total: number;
  mediaCount: number;
}

interface SpeciesListRecord {
  type: string;
  items: CachedSpeciesListItem[];
  updatedAt: number;
}

interface SpeciesDetailRecord {
  id: number;
  data: CachedSpeciesDetail;
  updatedAt: number;
}

interface SpeciesObservationsRecord {
  speciesId: number;
  items: CachedObservation[];
  updatedAt: number;
}

interface MetaRecord extends OfflineCacheMeta {
  key: string;
}

let dbPromise: Promise<IDBDatabase | null> | null = null;

function openGuideCacheDB(): Promise<IDBDatabase | null> {
  if (typeof window === 'undefined' || typeof indexedDB === 'undefined') {
    return Promise.resolve(null);
  }

  if (dbPromise) return dbPromise;

  dbPromise = new Promise<IDBDatabase | null>((resolve) => {
    try {
      const request = indexedDB.open(GUIDE_CACHE_DB_NAME, GUIDE_CACHE_DB_VERSION);

      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORE_SPECIES_LISTS)) {
          db.createObjectStore(STORE_SPECIES_LISTS, { keyPath: 'type' });
        }
        if (!db.objectStoreNames.contains(STORE_SPECIES_DETAILS)) {
          db.createObjectStore(STORE_SPECIES_DETAILS, { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains(STORE_SPECIES_OBSERVATIONS)) {
          db.createObjectStore(STORE_SPECIES_OBSERVATIONS, { keyPath: 'speciesId' });
        }
        if (!db.objectStoreNames.contains(STORE_META)) {
          db.createObjectStore(STORE_META, { keyPath: 'key' });
        }
      };

      request.onsuccess = () => {
        const db = request.result;
        db.onversionchange = () => {
          db.close();
          dbPromise = null;
        };
        db.onclose = () => {
          dbPromise = null;
        };
        resolve(db);
      };

      request.onerror = () => {
        console.warn('IndexedDB unavailable for offline field guide cache:', request.error);
        dbPromise = null;
        resolve(null);
      };

      request.onblocked = () => {
        console.warn('IndexedDB open blocked for offline field guide cache');
        dbPromise = null;
        resolve(null);
      };
    } catch (err) {
      console.warn('IndexedDB initialization failed for offline field guide cache:', err);
      dbPromise = null;
      resolve(null);
    }
  });

  return dbPromise;
}

function runStoreTx<T>(
  storeName: string,
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<T>
): Promise<T | null> {
  return new Promise(async (resolve) => {
    const db = await openGuideCacheDB();
    if (!db) {
      resolve(null);
      return;
    }

    try {
      const tx = db.transaction(storeName, mode);
      const store = tx.objectStore(storeName);
      const request = operation(store);

      let value: T | null = null;
      request.onsuccess = () => {
        value = request.result;
      };
      request.onerror = () => {
        resolve(null);
      };
      tx.oncomplete = () => {
        resolve(value);
      };
      tx.onerror = () => {
        resolve(null);
      };
      tx.onabort = () => {
        resolve(null);
      };
    } catch {
      resolve(null);
    }
  });
}

export function isOfflineCacheSupported(): boolean {
  return typeof window !== 'undefined' && typeof indexedDB !== 'undefined';
}

export function isNetworkError(error: unknown): boolean {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return true;
  }
  if (axios.isAxiosError(error)) {
    return !error.response;
  }
  return false;
}

async function cacheMediaUrl(
  cache: Cache | null,
  rawUrl: string | null | undefined,
  seenUrls: Set<string>
): Promise<boolean> {
  if (!cache) return false;
  const resolved = resolveMediaUrl(rawUrl);
  if (!resolved || seenUrls.has(resolved)) return false;
  seenUrls.add(resolved);

  try {
    const response = await fetch(resolved, { credentials: 'omit' });
    if (!response.ok) return false;
    await cache.put(resolved, response);
    return true;
  } catch {
    return false;
  }
}

export async function getCachedMediaObjectUrl(
  rawUrl: string | null | undefined
): Promise<string | null> {
  if (typeof window === 'undefined' || !('caches' in window)) return null;
  const resolved = resolveMediaUrl(rawUrl);
  if (!resolved) return null;

  try {
    const cache = await caches.open(GUIDE_MEDIA_CACHE_NAME);
    const match = await cache.match(resolved);
    if (!match) return null;
    const blob = await match.blob();
    return URL.createObjectURL(blob);
  } catch {
    return null;
  }
}

export async function getCachedSpeciesList(
  type: string
): Promise<CachedSpeciesListItem[] | null> {
  try {
    const record = await runStoreTx<SpeciesListRecord | undefined>(
      STORE_SPECIES_LISTS,
      'readonly',
      (store) => store.get(type)
    );
    return record?.items ?? null;
  } catch {
    return null;
  }
}

export async function getCachedSpeciesDetail(
  id: number
): Promise<CachedSpeciesDetail | null> {
  try {
    const record = await runStoreTx<SpeciesDetailRecord | undefined>(
      STORE_SPECIES_DETAILS,
      'readonly',
      (store) => store.get(id)
    );
    return record?.data ?? null;
  } catch {
    return null;
  }
}

export async function getCachedSpeciesObservations(
  id: number
): Promise<CachedObservation[] | null> {
  try {
    const record = await runStoreTx<SpeciesObservationsRecord | undefined>(
      STORE_SPECIES_OBSERVATIONS,
      'readonly',
      (store) => store.get(id)
    );
    return record?.items ?? null;
  } catch {
    return null;
  }
}

export async function getOfflineCacheMeta(): Promise<OfflineCacheMeta | null> {
  try {
    const record = await runStoreTx<MetaRecord | undefined>(
      STORE_META,
      'readonly',
      (store) => store.get(META_SUMMARY_KEY)
    );
    if (!record || typeof record.lastSyncedAt !== 'number') {
      return null;
    }
    return {
      lastSyncedAt: record.lastSyncedAt,
      speciesCount: record.speciesCount,
      mediaCount: record.mediaCount,
    };
  } catch {
    return null;
  }
}

export async function clearOfflineFieldGuideCache(): Promise<void> {
  try {
    const db = await openGuideCacheDB();
    if (db) {
      await new Promise<void>((resolve) => {
        try {
          const tx = db.transaction(
            [
              STORE_SPECIES_LISTS,
              STORE_SPECIES_DETAILS,
              STORE_SPECIES_OBSERVATIONS,
              STORE_META,
            ],
            'readwrite'
          );
          tx.objectStore(STORE_SPECIES_LISTS).clear();
          tx.objectStore(STORE_SPECIES_DETAILS).clear();
          tx.objectStore(STORE_SPECIES_OBSERVATIONS).clear();
          tx.objectStore(STORE_META).clear();
          tx.oncomplete = () => resolve();
          tx.onerror = () => resolve();
          tx.onabort = () => resolve();
        } catch {
          resolve();
        }
      });
    }
  } catch {
    // Graceful no-op when IDB is unavailable
  }

  try {
    if (typeof window !== 'undefined' && 'caches' in window) {
      await caches.delete(GUIDE_MEDIA_CACHE_NAME);
    }
  } catch {
    // Graceful no-op when Cache Storage is unavailable
  }
}

async function pruneStaleRecords(
  storeName: string,
  validIds: Set<number>
): Promise<void> {
  try {
    const db = await openGuideCacheDB();
    if (!db) return;

    await new Promise<void>((resolve) => {
      try {
        const tx = db.transaction(storeName, 'readwrite');
        const store = tx.objectStore(storeName);
        const keysReq = store.getAllKeys();
        keysReq.onsuccess = () => {
          for (const key of keysReq.result) {
            if (typeof key === 'number' && !validIds.has(key)) {
              store.delete(key);
            }
          }
        };
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
        tx.onabort = () => resolve();
      } catch {
        resolve();
      }
    });
  } catch {
    // Best-effort cleanup
  }
}

export async function syncFieldGuideOffline(
  onProgress?: (progress: OfflineSyncProgress) => void
): Promise<OfflineCacheMeta> {
  const db = await openGuideCacheDB();
  if (!db) {
    throw new Error(translate(getCurrentLanguage(), 'settings.offlineSyncNoStorage'));
  }

  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new Error(translate(getCurrentLanguage(), 'settings.offlineSyncOffline'));
  }

  onProgress?.({ phase: 'lists', completed: 0, total: 0, mediaCount: 0 });

  const now = Date.now();
  const listEntries: Array<{ type: SpeciesCategory; items: CachedSpeciesListItem[] }> = [];

  for (const type of SPECIES_CATEGORIES) {
    const response = await api.get<CachedSpeciesListItem[]>(endpoints.species.list(type));
    const items = Array.isArray(response.data) ? response.data : [];
    listEntries.push({ type, items });
    await runStoreTx<IDBValidKey>(STORE_SPECIES_LISTS, 'readwrite', (store) =>
      store.put({ type, items, updatedAt: now } satisfies SpeciesListRecord)
    );
  }

  const uniqueSpeciesMap = new Map<number, CachedSpeciesListItem>();
  for (const entry of listEntries) {
    for (const item of entry.items) {
      if (typeof item.id === 'number' && !uniqueSpeciesMap.has(item.id)) {
        uniqueSpeciesMap.set(item.id, item);
      }
    }
  }

  const speciesItems = Array.from(uniqueSpeciesMap.values());
  const total = speciesItems.length;
  let completed = 0;
  let savedSpeciesCount = 0;
  let mediaCount = 0;

  let mediaCache: Cache | null = null;
  try {
    if (typeof window !== 'undefined' && 'caches' in window) {
      mediaCache = await caches.open(GUIDE_MEDIA_CACHE_NAME);
    }
  } catch {
    mediaCache = null;
  }

  const seenMediaUrls = new Set<string>();
  onProgress?.({ phase: 'species', completed: 0, total, mediaCount: 0 });

  let cursor = 0;
  const workerCount = Math.min(SYNC_CONCURRENCY, Math.max(1, total));

  const runWorker = async () => {
    while (cursor < total) {
      const idx = cursor++;
      const item = speciesItems[idx];
      if (!item) continue;

      try {
        const [detailRes, obsRes] = await Promise.all([
          api.get<CachedSpeciesDetail>(endpoints.species.detail(item.id)),
          api.get<CachedObservation[]>(endpoints.species.observations(item.id)),
        ]);

        const detail = detailRes.data;
        const observations = Array.isArray(obsRes.data) ? obsRes.data : [];

        await Promise.all([
          runStoreTx<IDBValidKey>(STORE_SPECIES_DETAILS, 'readwrite', (store) =>
            store.put({ id: item.id, data: detail, updatedAt: Date.now() } satisfies SpeciesDetailRecord)
          ),
          runStoreTx<IDBValidKey>(STORE_SPECIES_OBSERVATIONS, 'readwrite', (store) =>
            store.put({
              speciesId: item.id,
              items: observations,
              updatedAt: Date.now(),
            } satisfies SpeciesObservationsRecord)
          ),
        ]);

        savedSpeciesCount += 1;

        const mediaTargets = [
          detail?.illustration_url,
          item.illustration_url,
          detail?.audio_description,
        ];
        for (const target of mediaTargets) {
          const cached = await cacheMediaUrl(mediaCache, target, seenMediaUrls);
          if (cached) {
            mediaCount += 1;
          }
        }
      } catch (err) {
        console.warn(`Failed to cache species ${item.id} for offline use:`, err);
      } finally {
        completed += 1;
        onProgress?.({ phase: 'species', completed, total, mediaCount });
      }
    }
  };

  if (total > 0) {
    await Promise.all(Array.from({ length: workerCount }, () => runWorker()));
    if (savedSpeciesCount === 0) {
      throw new Error(translate(getCurrentLanguage(), 'settings.offlineSyncFailed'));
    }
  }

  const validIds = new Set(uniqueSpeciesMap.keys());
  await Promise.all([
    pruneStaleRecords(STORE_SPECIES_DETAILS, validIds),
    pruneStaleRecords(STORE_SPECIES_OBSERVATIONS, validIds),
  ]);

  const meta: OfflineCacheMeta = {
    lastSyncedAt: Date.now(),
    speciesCount: savedSpeciesCount,
    mediaCount,
  };

  await runStoreTx<IDBValidKey>(STORE_META, 'readwrite', (store) =>
    store.put({ key: META_SUMMARY_KEY, ...meta } satisfies MetaRecord)
  );

  onProgress?.({ phase: 'done', completed: total, total, mediaCount });
  return meta;
}
