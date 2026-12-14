'use client';

import type { ObservationData } from '@/contexts/ObservationContext';

export const QUEUE_DB_NAME = 'nature_go_offline_v1';
export const QUEUE_DB_VERSION = 1;
export const SPECIMENS_STORE_NAME = 'specimens';
export const CREATED_AT_INDEX = 'by_createdAt';
export const ACTIVE_DRAFT_ID = 'active-draft';
export const MAX_QUEUED_SPECIMENS = 30;
export const MAX_IMAGE_DIM = 1600;
export const THUMBNAIL_DIM = 240;

export type SpecimenType = 'bird' | 'plant' | 'insect';
export type SpecimenOrgan = 'whole' | 'leaf' | 'flower' | 'fruit' | 'bark';
export type SpecimenStatus = 'draft' | 'pending' | 'identifying' | 'ready' | 'error';

export interface SpecimenLocation {
  latitude: number;
  longitude: number;
}

export interface QueuedSpecimen {
  id: string;
  imageBlob: Blob;
  thumbnailBlob?: Blob;
  type: SpecimenType;
  organ: SpecimenOrgan;
  datetime: string;
  location: SpecimenLocation | null;
  status: SpecimenStatus;
  errorMessage?: string;
  serverObservationId?: number;
  identificationResponse?: ObservationData;
  createdAt: number;
}

export class QueueFullError extends Error {
  constructor() {
    super(
      `Your Field Satchel is full (maximum ${MAX_QUEUED_SPECIMENS} specimens). Identify or discard some specimens first.`
    );
    this.name = 'QueueFullError';
  }
}

export class QueueUnavailableError extends Error {
  constructor() {
    super(
      'Offline storage is unavailable in this browser session (such as private browsing).'
    );
    this.name = 'QueueUnavailableError';
  }
}

let dbPromise: Promise<IDBDatabase | null> | null = null;
let persistenceRequested = false;

export function normalizeSpecimenOrgan(organ?: string | null): SpecimenOrgan {
  if (
    organ === 'leaf' ||
    organ === 'flower' ||
    organ === 'fruit' ||
    organ === 'bark' ||
    organ === 'whole'
  ) {
    return organ;
  }
  return 'whole';
}

export function generateSpecimenId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  const randomPart = Math.random().toString(36).slice(2, 10);
  const timePart = Date.now().toString(36);
  return `spec-${timePart}-${randomPart}`;
}

export function requestPersistentStorage(): void {
  if (persistenceRequested || typeof navigator === 'undefined') return;
  persistenceRequested = true;
  try {
    navigator.storage?.persist?.().catch(() => {});
  } catch {
    // Best-effort only
  }
}

function openQueueDB(): Promise<IDBDatabase | null> {
  if (typeof window === 'undefined' || typeof indexedDB === 'undefined') {
    return Promise.resolve(null);
  }

  if (dbPromise) return dbPromise;

  dbPromise = new Promise<IDBDatabase | null>((resolve) => {
    try {
      const request = indexedDB.open(QUEUE_DB_NAME, QUEUE_DB_VERSION);

      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(SPECIMENS_STORE_NAME)) {
          const store = db.createObjectStore(SPECIMENS_STORE_NAME, {
            keyPath: 'id',
          });
          store.createIndex(CREATED_AT_INDEX, 'createdAt', { unique: false });
        } else {
          const tx = request.transaction;
          const store = tx?.objectStore(SPECIMENS_STORE_NAME);
          if (store && !store.indexNames.contains(CREATED_AT_INDEX)) {
            store.createIndex(CREATED_AT_INDEX, 'createdAt', { unique: false });
          }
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
        console.warn('IndexedDB unavailable for Field Satchel:', request.error);
        dbPromise = null;
        resolve(null);
      };

      request.onblocked = () => {
        console.warn('IndexedDB open blocked for Field Satchel');
        dbPromise = null;
        resolve(null);
      };
    } catch (err) {
      console.warn('IndexedDB initialization failed:', err);
      dbPromise = null;
      resolve(null);
    }
  });

  return dbPromise;
}

export async function checkQueueAvailability(): Promise<boolean> {
  const db = await openQueueDB();
  return db !== null;
}

function runTransaction<T>(
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<T>
): Promise<T> {
  return new Promise(async (resolve, reject) => {
    const db = await openQueueDB();
    if (!db) {
      reject(new QueueUnavailableError());
      return;
    }

    try {
      const tx = db.transaction(SPECIMENS_STORE_NAME, mode);
      const store = tx.objectStore(SPECIMENS_STORE_NAME);
      const request = operation(store);

      let resultValue: T;
      request.onsuccess = () => {
        resultValue = request.result;
      };
      request.onerror = () => {
        reject(request.error || new Error('IndexedDB request failed'));
      };
      tx.oncomplete = () => {
        resolve(resultValue);
      };
      tx.onerror = () => {
        reject(tx.error || new Error('IndexedDB transaction failed'));
      };
      tx.onabort = () => {
        reject(tx.error || new Error('IndexedDB transaction aborted'));
      };
    } catch (err) {
      reject(err);
    }
  });
}

export async function getSpecimen(id: string): Promise<QueuedSpecimen | null> {
  try {
    const record = await runTransaction<QueuedSpecimen | undefined>('readonly', (store) =>
      store.get(id)
    );
    return record ?? null;
  } catch {
    return null;
  }
}

export async function listSpecimens(options?: {
  includeDraft?: boolean;
}): Promise<QueuedSpecimen[]> {
  try {
    const includeDraft = options?.includeDraft ?? false;
    const records = await runTransaction<QueuedSpecimen[]>('readonly', (store) => {
      if (store.indexNames.contains(CREATED_AT_INDEX)) {
        return store.index(CREATED_AT_INDEX).getAll();
      }
      return store.getAll();
    });
    const filtered = includeDraft
      ? records
      : records.filter((item) => item.id !== ACTIVE_DRAFT_ID && item.status !== 'draft');
    // Newest first for Field Satchel display
    return filtered.sort((a, b) => b.createdAt - a.createdAt);
  } catch {
    return [];
  }
}

export async function putSpecimen(specimen: QueuedSpecimen): Promise<void> {
  const db = await openQueueDB();
  if (!db) {
    throw new QueueUnavailableError();
  }

  requestPersistentStorage();

  const isNonDraft = specimen.id !== ACTIVE_DRAFT_ID && specimen.status !== 'draft';
  if (isNonDraft) {
    const existing = await getSpecimen(specimen.id);
    if (!existing) {
      const current = await listSpecimens({ includeDraft: false });
      if (current.length >= MAX_QUEUED_SPECIMENS) {
        throw new QueueFullError();
      }
    }
  }

  await runTransaction<IDBValidKey>('readwrite', (store) => store.put(specimen));
}

export async function updateSpecimenRecord(
  id: string,
  patch: Partial<Omit<QueuedSpecimen, 'id'>>
): Promise<QueuedSpecimen | null> {
  const existing = await getSpecimen(id);
  if (!existing) return null;

  const updated: QueuedSpecimen = {
    ...existing,
    ...patch,
    id: existing.id,
  };

  await runTransaction<IDBValidKey>('readwrite', (store) => store.put(updated));
  return updated;
}

export async function deleteSpecimen(id: string): Promise<void> {
  try {
    await runTransaction<undefined>('readwrite', (store) => store.delete(id));
  } catch {
    // Ignore when IDB is unavailable
  }
}

export async function clearAllSpecimens(): Promise<void> {
  try {
    await runTransaction<undefined>('readwrite', (store) => store.clear());
  } catch {
    // Ignore when IDB is unavailable
  }
}

export function dataUrlToBlob(dataUrl: string, fallbackMime = 'image/jpeg'): Blob {
  const hasPrefix = dataUrl.startsWith('data:');
  let mime = fallbackMime;
  let base64 = dataUrl;

  if (hasPrefix) {
    const commaIdx = dataUrl.indexOf(',');
    if (commaIdx !== -1) {
      const header = dataUrl.slice(5, commaIdx);
      const semiIdx = header.indexOf(';');
      if (semiIdx !== -1) {
        mime = header.slice(0, semiIdx) || fallbackMime;
      }
      base64 = dataUrl.slice(commaIdx + 1);
    }
  }

  const binaryString = atob(base64);
  const length = binaryString.length;
  const bytes = new Uint8Array(length);
  for (let i = 0; i < length; i++) {
    bytes[i] = binaryString.charCodeAt(i);
  }
  return new Blob([bytes], { type: mime });
}

export function base64ToBlob(base64OrDataUrl: string, mimeType = 'image/jpeg'): Blob {
  return dataUrlToBlob(base64OrDataUrl, mimeType);
}

export function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error || new Error('Failed to read blob'));
    reader.readAsDataURL(blob);
  });
}

export async function blobToBase64(blob: Blob): Promise<string> {
  const dataUrl = await blobToDataUrl(blob);
  const commaIdx = dataUrl.indexOf(',');
  return commaIdx !== -1 ? dataUrl.slice(commaIdx + 1) : dataUrl;
}

function canvasToJpegBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob);
        } else {
          // Fallback via toDataURL if toBlob returns null
          try {
            const dataUrl = canvas.toDataURL('image/jpeg', quality);
            resolve(dataUrlToBlob(dataUrl, 'image/jpeg'));
          } catch (err) {
            reject(err);
          }
        }
      },
      'image/jpeg',
      quality
    );
  });
}

function loadImageElement(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new window.Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('Could not decode image'));
    img.src = src;
  });
}

function drawResizedCanvas(
  img: HTMLImageElement,
  maxDim: number
): HTMLCanvasElement | null {
  let { naturalWidth: width, naturalHeight: height } = img;
  if (!width || !height) {
    width = img.width;
    height = img.height;
  }
  if (!width || !height) return null;

  if (width > maxDim || height > maxDim) {
    const scale = maxDim / Math.max(width, height);
    width = Math.max(1, Math.round(width * scale));
    height = Math.max(1, Math.round(height * scale));
  }

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(img, 0, 0, width, height);
  return canvas;
}

export async function createThumbnailFromBlob(
  blob: Blob,
  maxDim = THUMBNAIL_DIM
): Promise<Blob | undefined> {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return undefined;
  }
  const objectUrl = URL.createObjectURL(blob);
  try {
    const img = await loadImageElement(objectUrl);
    const canvas = drawResizedCanvas(img, maxDim);
    if (!canvas) return undefined;
    return await canvasToJpegBlob(canvas, 0.72);
  } catch {
    return undefined;
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function downscaleImageFile(
  file: Blob,
  maxDim = MAX_IMAGE_DIM,
  quality = 0.8
): Promise<{ imageBlob: Blob; thumbnailBlob?: Blob; base64: string }> {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    const base64 = await blobToBase64(file);
    return { imageBlob: file, base64 };
  }

  const objectUrl = URL.createObjectURL(file);
  try {
    const img = await loadImageElement(objectUrl);
    const fullCanvas = drawResizedCanvas(img, maxDim);
    const imageBlob = fullCanvas ? await canvasToJpegBlob(fullCanvas, quality) : file;

    const thumbCanvas = drawResizedCanvas(img, THUMBNAIL_DIM);
    const thumbnailBlob = thumbCanvas
      ? await canvasToJpegBlob(thumbCanvas, 0.72).catch(() => undefined)
      : undefined;

    const base64 = await blobToBase64(imageBlob);
    return { imageBlob, thumbnailBlob, base64 };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function prepareBlobsFromBase64(
  base64OrDataUrl: string,
  maxDim = MAX_IMAGE_DIM
): Promise<{ imageBlob: Blob; thumbnailBlob?: Blob }> {
  const rawBlob = base64ToBlob(base64OrDataUrl, 'image/jpeg');
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return { imageBlob: rawBlob };
  }

  const objectUrl = URL.createObjectURL(rawBlob);
  try {
    const img = await loadImageElement(objectUrl);
    const needsResize =
      img.naturalWidth > maxDim || img.naturalHeight > maxDim;
    let imageBlob = rawBlob;
    if (needsResize) {
      const fullCanvas = drawResizedCanvas(img, maxDim);
      if (fullCanvas) {
        imageBlob = await canvasToJpegBlob(fullCanvas, 0.8);
      }
    }
    const thumbCanvas = drawResizedCanvas(img, THUMBNAIL_DIM);
    const thumbnailBlob = thumbCanvas
      ? await canvasToJpegBlob(thumbCanvas, 0.72).catch(() => undefined)
      : undefined;
    return { imageBlob, thumbnailBlob };
  } catch {
    return { imageBlob: rawBlob };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function saveActiveDraft(draft: {
  imageBase64: string;
  type: SpecimenType;
  organ: SpecimenOrgan | 'auto';
  datetime: string;
  location: SpecimenLocation | null;
}): Promise<void> {
  try {
    const imageBlob = base64ToBlob(draft.imageBase64, 'image/jpeg');
    const specimen: QueuedSpecimen = {
      id: ACTIVE_DRAFT_ID,
      imageBlob,
      type: draft.type,
      organ: normalizeSpecimenOrgan(draft.organ),
      datetime: draft.datetime,
      location: draft.location,
      status: 'draft',
      createdAt: Date.now(),
    };
    await putSpecimen(specimen);
  } catch {
    // Graceful no-op when IndexedDB is unavailable
  }
}

export async function getActiveDraft(): Promise<QueuedSpecimen | null> {
  return getSpecimen(ACTIVE_DRAFT_ID);
}

export async function clearActiveDraft(): Promise<void> {
  await deleteSpecimen(ACTIVE_DRAFT_ID);
}
