'use client';

import {
  createContext,
  useContext,
  useState,
  useCallback,
  useMemo,
  ReactNode,
} from 'react';
import { getCurrentLanguage, translate } from '@/lib/i18nCore';

export interface LocationCoords {
  latitude: number;
  longitude: number;
}

interface LocationState {
  location: LocationCoords | null;
  isLoading: boolean;
  error: string | null;
}

interface LocationContextValue {
  locationState: LocationState;
  refreshLocation: () => Promise<LocationCoords | null>;
  requestLocation: () => Promise<LocationCoords | null>;
}

const LocationContext = createContext<LocationContextValue | undefined>(undefined);

export function LocationProvider({ children }: { children: ReactNode }) {
  // Do NOT prompt geolocation automatically on landing page mount;
  // pages that need GPS (/camera, /map, /observation/confirm) call requestLocation() lazily.
  const [state, setState] = useState<LocationState>({
    location: null,
    isLoading: false,
    error: null,
  });

  const requestLocation = useCallback((): Promise<LocationCoords | null> => {
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      setState({
        location: null,
        isLoading: false,
        error: translate(getCurrentLanguage(), 'map.geolocationUnsupported'),
      });
      return Promise.resolve(null);
    }

    setState((prev) => ({ ...prev, isLoading: true, error: null }));

    return new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (position) => {
          const coords: LocationCoords = {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
          };
          setState({
            location: coords,
            isLoading: false,
            error: null,
          });
          resolve(coords);
        },
        (err) => {
          console.error('Geolocation error:', err.message);
          setState((prev) => ({
            ...prev,
            isLoading: false,
            error: err.message,
          }));
          resolve(null);
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
      );
    });
  }, []);

  const value = useMemo<LocationContextValue>(
    () => ({
      locationState: state,
      refreshLocation: requestLocation,
      requestLocation,
    }),
    [state, requestLocation]
  );

  return (
    <LocationContext.Provider value={value}>
      {children}
    </LocationContext.Provider>
  );
}

export function useLocation() {
  const context = useContext(LocationContext);
  if (!context) {
    throw new Error('useLocation must be used within a LocationProvider');
  }
  return context;
}
