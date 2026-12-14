'use client';

import React, {
  createContext,
  useContext,
  useReducer,
  useMemo,
  useEffect,
  useRef,
  ReactNode,
} from 'react';
import { GameNotification } from '@/contexts/NotificationContext';
import {
  ACTIVE_DRAFT_ID,
  base64ToBlob,
  blobToBase64,
  clearActiveDraft,
  getActiveDraft,
  normalizeSpecimenOrgan,
  saveActiveDraft,
  updateSpecimenRecord,
} from '@/lib/specimenQueue';

export interface ObservationLocation {
  latitude: number;
  longitude: number;
}

export interface IdentificationResult {
  species: {
    id: number;
    commonNames: string[];
    scientificNameWithoutAuthor: string;
  };
  confidence: number;
}

export interface ObservationData {
  id: number;
  type: string;
  species: number | null;
  rarity?: string;
  rarity_reason?: string;
  is_vagrant?: boolean;
  xp?: {
    xp_gained?: number;
    total: number;
    breakdown: { value: number; reason: Record<string, string> }[];
    level?: number;
  };
  achievements?: {
    new_species?: boolean;
    species_name?: string;
    species_illustration_url?: string | null;
    species_rarity?: string;
    species_rarity_reason?: string;
    species_is_vagrant?: boolean;
    level_up?: { old_level: number; new_level: number };
    poster_updates?: {
      poster_name: string;
      poster_id: string;
      old_level: string | null;
      new_level: string | null;
      seen_count?: number;
      total_count?: number;
    }[];
    milestones?: {
      title: string;
      message: string;
      milestone_key?: string;
    }[];
  };
  notifications?: GameNotification[];
  identification_response?: {
    results: IdentificationResult[];
  };
  extra_photos?: {
    id: number;
    image: string;
    organ: string;
  }[];
}

export const MAX_EXTRA_PHOTOS = 4;

export interface ExtraPhoto {
  image: string;
  organ: string;
}

export type ObservationOrgan = 'whole' | 'leaf' | 'flower' | 'fruit' | 'bark' | 'auto';

export interface ObservationState {
  image: string | null;
  extraPhotos: ExtraPhoto[];
  datetime: string | null;
  location: ObservationLocation | null;
  type: 'bird' | 'plant' | 'insect';
  organ: ObservationOrgan;
  data: ObservationData | null;
  queueId: string | null;
  draftHydrated: boolean;
}

export interface QueuedObservationPayload {
  queueId: string | null;
  image: string;
  extraPhotos?: ExtraPhoto[];
  datetime: string | null;
  location: ObservationLocation | null;
  type: 'bird' | 'plant' | 'insect';
  organ: ObservationOrgan;
  data?: ObservationData | null;
}

interface ObservationMethods {
  setObservationImage: (image: string) => void;
  addExtraPhoto: (photo: ExtraPhoto) => void;
  updateExtraPhoto: (index: number, patch: Partial<ExtraPhoto>) => void;
  removeExtraPhoto: (index: number) => void;
  setExtraPhotos: (photos: ExtraPhoto[]) => void;
  setObservationDatetime: (datetime: string) => void;
  setObservationLocation: (location: ObservationLocation) => void;
  setObservationTypeOrOrgan: (typeOrOrgan: string) => void;
  setObservationData: (data: ObservationData) => void;
  setObservationQueueId: (queueId: string | null) => void;
  loadQueuedObservation: (payload: QueuedObservationPayload) => void;
  clearObservation: () => void;
}

interface ObservationContextType {
  observationState: ObservationState;
  observationMethods: ObservationMethods;
}

const ObservationContext = createContext<ObservationContextType | undefined>(undefined);

type ObservationAction =
  | { type: 'SET_IMAGE'; image: string }
  | { type: 'ADD_EXTRA_PHOTO'; photo: ExtraPhoto }
  | { type: 'UPDATE_EXTRA_PHOTO'; index: number; patch: Partial<ExtraPhoto> }
  | { type: 'REMOVE_EXTRA_PHOTO'; index: number }
  | { type: 'SET_EXTRA_PHOTOS'; photos: ExtraPhoto[] }
  | { type: 'SET_DATETIME'; datetime: string }
  | { type: 'SET_LOCATION'; location: ObservationLocation }
  | { type: 'SET_TYPE_OR_ORGAN'; typeOrOrgan: string }
  | { type: 'SET_DATA'; data: ObservationData }
  | { type: 'SET_QUEUE_ID'; queueId: string | null }
  | { type: 'LOAD_QUEUED'; payload: QueuedObservationPayload }
  | { type: 'HYDRATE_DRAFT'; payload: QueuedObservationPayload }
  | { type: 'MARK_DRAFT_HYDRATED' }
  | { type: 'CLEAR' };

const observationReducer = (
  prevState: ObservationState,
  action: ObservationAction
): ObservationState => {
  switch (action.type) {
    case 'SET_IMAGE':
      return { ...prevState, image: action.image };
    case 'ADD_EXTRA_PHOTO': {
      if (prevState.extraPhotos.length >= MAX_EXTRA_PHOTOS) {
        return prevState;
      }
      return {
        ...prevState,
        extraPhotos: [...prevState.extraPhotos, action.photo],
      };
    }
    case 'UPDATE_EXTRA_PHOTO': {
      if (action.index < 0 || action.index >= prevState.extraPhotos.length) {
        return prevState;
      }
      return {
        ...prevState,
        extraPhotos: prevState.extraPhotos.map((item, i) =>
          i === action.index ? { ...item, ...action.patch } : item
        ),
      };
    }
    case 'REMOVE_EXTRA_PHOTO':
      return {
        ...prevState,
        extraPhotos: prevState.extraPhotos.filter((_, i) => i !== action.index),
      };
    case 'SET_EXTRA_PHOTOS':
      return {
        ...prevState,
        extraPhotos: action.photos.slice(0, MAX_EXTRA_PHOTOS),
      };
    case 'SET_DATETIME':
      return { ...prevState, datetime: action.datetime };
    case 'SET_LOCATION':
      return { ...prevState, location: action.location };
    case 'SET_TYPE_OR_ORGAN': {
      const obsType: 'bird' | 'plant' | 'insect' =
        action.typeOrOrgan === 'bird'
          ? 'bird'
          : action.typeOrOrgan === 'insect'
            ? 'insect'
            : 'plant';
      const organ: ObservationOrgan =
        action.typeOrOrgan === 'bird' || action.typeOrOrgan === 'insect'
          ? 'whole'
          : action.typeOrOrgan === 'plant'
            ? 'auto'
            : (action.typeOrOrgan as ObservationOrgan);
      return {
        ...prevState,
        type: obsType,
        organ,
      };
    }
    case 'SET_DATA':
      return { ...prevState, data: action.data };
    case 'SET_QUEUE_ID':
      return { ...prevState, queueId: action.queueId };
    case 'LOAD_QUEUED':
      return {
        image: action.payload.image,
        extraPhotos: (action.payload.extraPhotos ?? []).slice(0, MAX_EXTRA_PHOTOS),
        datetime: action.payload.datetime,
        location: action.payload.location,
        type: action.payload.type,
        organ: action.payload.organ,
        data: action.payload.data ?? null,
        queueId: action.payload.queueId,
        draftHydrated: true,
      };
    case 'HYDRATE_DRAFT':
      if (prevState.image) {
        return { ...prevState, draftHydrated: true };
      }
      return {
        image: action.payload.image,
        extraPhotos: (action.payload.extraPhotos ?? []).slice(0, MAX_EXTRA_PHOTOS),
        datetime: action.payload.datetime,
        location: action.payload.location,
        type: action.payload.type,
        organ: action.payload.organ,
        data: null,
        queueId: null,
        draftHydrated: true,
      };
    case 'MARK_DRAFT_HYDRATED':
      return prevState.draftHydrated
        ? prevState
        : { ...prevState, draftHydrated: true };
    case 'CLEAR':
      return {
        image: null,
        extraPhotos: [],
        datetime: null,
        location: null,
        type: 'bird',
        organ: 'whole',
        data: null,
        queueId: null,
        draftHydrated: true,
      };
    default:
      return prevState;
  }
};

const initialState: ObservationState = {
  image: null,
  extraPhotos: [],
  datetime: null,
  location: null,
  type: 'bird',
  organ: 'whole',
  data: null,
  queueId: null,
  draftHydrated: false,
};

export function ObservationProvider({ children }: { children: ReactNode }) {
  const [observationState, dispatch] = useReducer(observationReducer, initialState);
  const hasExplicitActionRef = useRef(false);
  const lastSyncedDraftImageRef = useRef<string | null>(null);

  // Hydrate iOS-eviction active draft from IndexedDB on initial mount when memory is empty
  useEffect(() => {
    let cancelled = false;

    const hydrateDraft = async () => {
      try {
        const draft = await getActiveDraft();
        if (cancelled || hasExplicitActionRef.current) {
          if (!cancelled) dispatch({ type: 'MARK_DRAFT_HYDRATED' });
          return;
        }
        if (draft?.imageBlob) {
          const base64 = await blobToBase64(draft.imageBlob);
          if (cancelled || hasExplicitActionRef.current) {
            if (!cancelled) dispatch({ type: 'MARK_DRAFT_HYDRATED' });
            return;
          }
          dispatch({
            type: 'HYDRATE_DRAFT',
            payload: {
              queueId: null,
              image: base64,
              datetime: draft.datetime || new Date().toISOString(),
              location: draft.location,
              type: draft.type,
              organ:
                draft.type === 'plant' && draft.organ === 'whole'
                  ? 'auto'
                  : draft.organ,
              data: null,
            },
          });
          return;
        }
      } catch {
        // Non-fatal fallback when IDB is unavailable
      }
      if (!cancelled) {
        dispatch({ type: 'MARK_DRAFT_HYDRATED' });
      }
    };

    hydrateDraft();

    return () => {
      cancelled = true;
    };
  }, []);

  // Keep active-draft metadata and image in IDB updated while editing a fresh (non-queued) capture
  useEffect(() => {
    if (!observationState.image || observationState.queueId || observationState.data) {
      return;
    }

    const syncDraft = async () => {
      try {
        const imageChanged = lastSyncedDraftImageRef.current !== observationState.image;
        const patch: {
          type: ObservationState['type'];
          organ: ReturnType<typeof normalizeSpecimenOrgan>;
          datetime: string;
          location: ObservationLocation | null;
          imageBlob?: Blob;
        } = {
          type: observationState.type,
          organ:
            observationState.type === 'plant'
              ? normalizeSpecimenOrgan(observationState.organ)
              : 'whole',
          datetime: observationState.datetime || new Date().toISOString(),
          location: observationState.location,
        };
        if (imageChanged && observationState.image) {
          patch.imageBlob = base64ToBlob(observationState.image, 'image/jpeg');
        }

        const updated = await updateSpecimenRecord(ACTIVE_DRAFT_ID, patch);
        if (!updated && observationState.image) {
          await saveActiveDraft({
            imageBase64: observationState.image,
            type: observationState.type,
            organ: observationState.organ,
            datetime: observationState.datetime || new Date().toISOString(),
            location: observationState.location,
          });
        }
        lastSyncedDraftImageRef.current = observationState.image;
      } catch {
        // Ignore IDB errors
      }
    };

    syncDraft();
  }, [
    observationState.image,
    observationState.queueId,
    observationState.data,
    observationState.type,
    observationState.organ,
    observationState.datetime,
    observationState.location,
  ]);

  const observationMethods = useMemo<ObservationMethods>(
    () => ({
      setObservationImage: (image: string) => {
        hasExplicitActionRef.current = true;
        dispatch({ type: 'SET_IMAGE', image });
      },
      addExtraPhoto: (photo: ExtraPhoto) => {
        dispatch({ type: 'ADD_EXTRA_PHOTO', photo });
      },
      updateExtraPhoto: (index: number, patch: Partial<ExtraPhoto>) => {
        dispatch({ type: 'UPDATE_EXTRA_PHOTO', index, patch });
      },
      removeExtraPhoto: (index: number) => {
        dispatch({ type: 'REMOVE_EXTRA_PHOTO', index });
      },
      setExtraPhotos: (photos: ExtraPhoto[]) => {
        dispatch({ type: 'SET_EXTRA_PHOTOS', photos });
      },
      setObservationDatetime: (datetime: string) => {
        dispatch({ type: 'SET_DATETIME', datetime });
      },
      setObservationLocation: (location: ObservationLocation) => {
        dispatch({ type: 'SET_LOCATION', location });
      },
      setObservationTypeOrOrgan: (typeOrOrgan: string) => {
        dispatch({ type: 'SET_TYPE_OR_ORGAN', typeOrOrgan });
      },
      setObservationData: (data: ObservationData) => {
        dispatch({ type: 'SET_DATA', data });
      },
      setObservationQueueId: (queueId: string | null) => {
        dispatch({ type: 'SET_QUEUE_ID', queueId });
      },
      loadQueuedObservation: (payload: QueuedObservationPayload) => {
        hasExplicitActionRef.current = true;
        lastSyncedDraftImageRef.current = null;
        dispatch({ type: 'LOAD_QUEUED', payload });
      },
      clearObservation: () => {
        hasExplicitActionRef.current = true;
        lastSyncedDraftImageRef.current = null;
        dispatch({ type: 'CLEAR' });
        clearActiveDraft().catch(() => {});
      },
    }),
    []
  );

  const value = useMemo(
    () => ({ observationState, observationMethods }),
    [observationState, observationMethods]
  );

  return (
    <ObservationContext.Provider value={value}>
      {children}
    </ObservationContext.Provider>
  );
}

export function useObservation() {
  const context = useContext(ObservationContext);
  if (!context) {
    throw new Error('useObservation must be used within an ObservationProvider');
  }
  return context;
}
