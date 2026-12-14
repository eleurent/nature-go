'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  ReactNode,
} from 'react';
import axios from 'axios';
import { api, endpoints } from '@/lib/api';
import { getCurrentLanguage, translate } from '@/lib/i18nCore';
import { useAuth } from '@/contexts/AuthContext';
import type { ObservationData } from '@/contexts/ObservationContext';
import {
  blobToBase64,
  checkQueueAvailability,
  clearAllSpecimens,
  deleteSpecimen,
  generateSpecimenId,
  getSpecimen,
  listSpecimens,
  normalizeSpecimenOrgan,
  prepareBlobsFromBase64,
  putSpecimen,
  QueuedSpecimen,
  SpecimenLocation,
  SpecimenOrgan,
  SpecimenType,
  updateSpecimenRecord,
} from '@/lib/specimenQueue';

export interface EnqueueSpecimenInput {
  imageBase64?: string;
  imageBlob?: Blob;
  thumbnailBlob?: Blob;
  type: SpecimenType;
  organ?: SpecimenOrgan | 'auto';
  datetime?: string;
  location: SpecimenLocation | null;
}

export interface IdentifyOneResult {
  ok: boolean;
  specimen?: QueuedSpecimen;
  error?: string;
  needsLocation?: boolean;
}

export interface IdentifyAllResult {
  succeeded: number;
  failed: number;
  skippedNoLocation: number;
  abortedOffline: boolean;
}

interface SpecimenQueueContextType {
  items: QueuedSpecimen[];
  pendingCount: number;
  readyCount: number;
  isAvailable: boolean;
  isLoading: boolean;
  isIdentifyingAll: boolean;
  identifyingProgress: { current: number; total: number } | null;
  refreshQueue: () => Promise<void>;
  enqueueSpecimen: (input: EnqueueSpecimenInput) => Promise<QueuedSpecimen>;
  updateSpecimen: (
    id: string,
    patch: Partial<Omit<QueuedSpecimen, 'id'>>
  ) => Promise<QueuedSpecimen | null>;
  removeSpecimen: (
    id: string,
    options?: { deleteServerObservation?: boolean }
  ) => Promise<void>;
  identifyOne: (id: string) => Promise<IdentifyOneResult>;
  identifyAll: () => Promise<IdentifyAllResult>;
  clearQueue: () => Promise<void>;
}

const SpecimenQueueContext = createContext<SpecimenQueueContextType | undefined>(
  undefined
);

function extractApiError(err: unknown): string {
  const lang = getCurrentLanguage();
  if (axios.isAxiosError(err)) {
    if (!err.response) {
      return translate(lang, 'queue.errNetwork');
    }
    const data = err.response.data;
    if (data && typeof data === 'object') {
      const detail = (data as Record<string, unknown>).detail;
      if (typeof detail === 'string' && detail.trim()) return detail;
      const errorField = (data as Record<string, unknown>).error;
      if (typeof errorField === 'string' && errorField.trim()) return errorField;
    }
    if (err.response.status === 429) {
      return translate(lang, 'queue.errRateLimit');
    }
    if (err.response.status >= 500) {
      return translate(lang, 'queue.errServer');
    }
    return translate(lang, 'queue.errHttp', { status: err.response.status });
  }
  return err instanceof Error ? err.message : translate(lang, 'queue.errGeneric');
}

const BATCH_PACING_MS = 350;

export function SpecimenQueueProvider({ children }: { children: ReactNode }) {
  const { authState } = useAuth();
  const [items, setItems] = useState<QueuedSpecimen[]>([]);
  const [isAvailable, setIsAvailable] = useState<boolean>(true);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isIdentifyingAll, setIsIdentifyingAll] = useState<boolean>(false);
  const [identifyingProgress, setIdentifyingProgress] = useState<{
    current: number;
    total: number;
  } | null>(null);

  const identifyingIdsRef = useRef<Set<string>>(new Set());
  const identifyingAllRef = useRef<boolean>(false);
  const itemsRef = useRef<QueuedSpecimen[]>([]);
  itemsRef.current = items;

  const refreshQueue = useCallback(async () => {
    const available = await checkQueueAvailability();
    setIsAvailable(available);
    if (!available) {
      setItems([]);
      setIsLoading(false);
      return;
    }

    const stored = await listSpecimens({ includeDraft: false });
    // Recover any items left in 'identifying' state from an interrupted session
    const recovered: QueuedSpecimen[] = [];
    for (const item of stored) {
      if (item.status === 'identifying' && !identifyingIdsRef.current.has(item.id)) {
        const updated = await updateSpecimenRecord(item.id, {
          status: 'pending',
          errorMessage: undefined,
        }).catch(() => null);
        recovered.push(updated ?? { ...item, status: 'pending', errorMessage: undefined });
      } else {
        recovered.push(item);
      }
    }
    setItems(recovered);
    setIsLoading(false);
  }, []);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      setItems([]);
      setIsLoading(false);
      return;
    }
    refreshQueue();
  }, [authState.isLoading, authState.userToken, refreshQueue]);

  const enqueueSpecimen = useCallback(
    async (input: EnqueueSpecimenInput): Promise<QueuedSpecimen> => {
      let imageBlob = input.imageBlob;
      let thumbnailBlob = input.thumbnailBlob;

      if (!imageBlob && input.imageBase64) {
        const prepared = await prepareBlobsFromBase64(input.imageBase64);
        imageBlob = prepared.imageBlob;
        thumbnailBlob = thumbnailBlob ?? prepared.thumbnailBlob;
      }

      if (!imageBlob) {
        throw new Error(translate(getCurrentLanguage(), 'queue.errNoPhoto'));
      }

      const specimen: QueuedSpecimen = {
        id: generateSpecimenId(),
        imageBlob,
        thumbnailBlob,
        type: input.type,
        organ:
          input.type === 'plant'
            ? normalizeSpecimenOrgan(input.organ)
            : 'whole',
        datetime: input.datetime || new Date().toISOString(),
        location: input.location,
        status: 'pending',
        createdAt: Date.now(),
      };

      await putSpecimen(specimen);
      setIsAvailable(true);
      setItems((prev) => [specimen, ...prev.filter((item) => item.id !== specimen.id)]);
      return specimen;
    },
    []
  );

  const updateSpecimen = useCallback(
    async (
      id: string,
      patch: Partial<Omit<QueuedSpecimen, 'id'>>
    ): Promise<QueuedSpecimen | null> => {
      const normalizedPatch = { ...patch };
      if (normalizedPatch.organ !== undefined) {
        normalizedPatch.organ = normalizeSpecimenOrgan(normalizedPatch.organ);
      }
      const updated = await updateSpecimenRecord(id, normalizedPatch);
      if (updated) {
        setItems((prev) =>
          prev.map((item) => (item.id === id ? updated : item))
        );
      }
      return updated;
    },
    []
  );

  const removeSpecimen = useCallback(
    async (
      id: string,
      options?: { deleteServerObservation?: boolean }
    ): Promise<void> => {
      const existing =
        itemsRef.current.find((item) => item.id === id) ?? (await getSpecimen(id));

      if (options?.deleteServerObservation && existing?.serverObservationId) {
        api
          .delete(endpoints.observations.delete(existing.serverObservationId))
          .catch(() => {
            // Best-effort cleanup of unconfirmed server draft
          });
      }

      await deleteSpecimen(id);
      setItems((prev) => prev.filter((item) => item.id !== id));
    },
    []
  );

  const identifyOne = useCallback(async (id: string): Promise<IdentifyOneResult> => {
    const lang = getCurrentLanguage();
    if (identifyingIdsRef.current.has(id)) {
      return { ok: false, error: translate(lang, 'queue.errAlreadyIdentifying') };
    }

    const item =
      itemsRef.current.find((entry) => entry.id === id) ?? (await getSpecimen(id));
    if (!item) {
      return { ok: false, error: translate(lang, 'queue.errNotFound') };
    }

    if (item.status === 'ready' && item.identificationResponse) {
      return { ok: true, specimen: item };
    }

    if (
      !item.location ||
      item.location.latitude == null ||
      item.location.longitude == null
    ) {
      return {
        ok: false,
        needsLocation: true,
        error: translate(lang, 'queue.errNeedsLocation'),
      };
    }

    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      return { ok: false, error: translate(lang, 'queue.errOffline') };
    }

    identifyingIdsRef.current.add(id);

    try {
      const marking = await updateSpecimenRecord(id, {
        status: 'identifying',
        errorMessage: undefined,
      });
      if (marking) {
        setItems((prev) => prev.map((entry) => (entry.id === id ? marking : entry)));
      }

      const base64 = await blobToBase64(item.imageBlob);
      const formData = new FormData();
      formData.append('image', base64);
      formData.append('type', item.type);
      formData.append('organ', normalizeSpecimenOrgan(item.organ));
      formData.append('location', JSON.stringify(item.location));
      if (item.datetime) {
        formData.append('datetime', item.datetime);
      }

      const response = await api.post<ObservationData>(
        endpoints.observations.create,
        formData,
        {
          headers: { 'Content-Type': 'multipart/form-data' },
        }
      );

      const responseData = response.data;
      const updated = await updateSpecimenRecord(id, {
        status: 'ready',
        errorMessage: undefined,
        serverObservationId: responseData?.id,
        identificationResponse: responseData,
      });

      if (updated) {
        setItems((prev) => prev.map((entry) => (entry.id === id ? updated : entry)));
      }

      return { ok: true, specimen: updated ?? undefined };
    } catch (err) {
      const message = extractApiError(err);
      const isNetworkFailure = !axios.isAxiosError(err) || !err.response;
      const updated = await updateSpecimenRecord(id, {
        status: isNetworkFailure ? 'pending' : 'error',
        errorMessage: message,
      }).catch(() => null);

      if (updated) {
        setItems((prev) => prev.map((entry) => (entry.id === id ? updated : entry)));
      }

      return { ok: false, error: message };
    } finally {
      identifyingIdsRef.current.delete(id);
    }
  }, []);

  const identifyAll = useCallback(async (): Promise<IdentifyAllResult> => {
    if (identifyingAllRef.current) {
      return { succeeded: 0, failed: 0, skippedNoLocation: 0, abortedOffline: false };
    }

    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      return { succeeded: 0, failed: 0, skippedNoLocation: 0, abortedOffline: true };
    }

    const candidates = [...itemsRef.current]
      .filter((item) => item.status === 'pending' || item.status === 'error')
      .sort((a, b) => a.createdAt - b.createdAt);

    const withLocation = candidates.filter(
      (item) =>
        item.location != null &&
        item.location.latitude != null &&
        item.location.longitude != null
    );
    const skippedNoLocation = candidates.length - withLocation.length;

    if (withLocation.length === 0) {
      return { succeeded: 0, failed: 0, skippedNoLocation, abortedOffline: false };
    }

    identifyingAllRef.current = true;
    setIsIdentifyingAll(true);
    setIdentifyingProgress({ current: 0, total: withLocation.length });

    let succeeded = 0;
    let failed = 0;
    let abortedOffline = false;

    try {
      for (let i = 0; i < withLocation.length; i++) {
        if (typeof navigator !== 'undefined' && !navigator.onLine) {
          abortedOffline = true;
          break;
        }
        setIdentifyingProgress({ current: i + 1, total: withLocation.length });
        const result = await identifyOne(withLocation[i].id);
        if (result.ok) {
          succeeded += 1;
        } else {
          failed += 1;
        }

        if (i < withLocation.length - 1) {
          await new Promise((resolve) => setTimeout(resolve, BATCH_PACING_MS));
        }
      }
    } finally {
      identifyingAllRef.current = false;
      setIsIdentifyingAll(false);
      setIdentifyingProgress(null);
    }

    return { succeeded, failed, skippedNoLocation, abortedOffline };
  }, [identifyOne]);

  const clearQueue = useCallback(async () => {
    await clearAllSpecimens();
    setItems([]);
  }, []);

  const pendingCount = useMemo(
    () =>
      items.filter(
        (item) =>
          item.status === 'pending' ||
          item.status === 'identifying' ||
          item.status === 'error'
      ).length,
    [items]
  );

  const readyCount = useMemo(
    () => items.filter((item) => item.status === 'ready').length,
    [items]
  );

  const value = useMemo<SpecimenQueueContextType>(
    () => ({
      items,
      pendingCount,
      readyCount,
      isAvailable,
      isLoading,
      isIdentifyingAll,
      identifyingProgress,
      refreshQueue,
      enqueueSpecimen,
      updateSpecimen,
      removeSpecimen,
      identifyOne,
      identifyAll,
      clearQueue,
    }),
    [
      items,
      pendingCount,
      readyCount,
      isAvailable,
      isLoading,
      isIdentifyingAll,
      identifyingProgress,
      refreshQueue,
      enqueueSpecimen,
      updateSpecimen,
      removeSpecimen,
      identifyOne,
      identifyAll,
      clearQueue,
    ]
  );

  return (
    <SpecimenQueueContext.Provider value={value}>
      {children}
    </SpecimenQueueContext.Provider>
  );
}

export function useSpecimenQueue() {
  const context = useContext(SpecimenQueueContext);
  if (!context) {
    throw new Error('useSpecimenQueue must be used within a SpecimenQueueProvider');
  }
  return context;
}
