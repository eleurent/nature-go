'use client';

import axios from 'axios';
import React, {
  createContext,
  useContext,
  useEffect,
  useReducer,
  useMemo,
  useRef,
  ReactNode,
} from 'react';
import { api, endpoints } from '@/lib/api';
import { AVATAR_PATHS } from '@/lib/avatars';
import { useAuth } from '@/contexts/AuthContext';
import { useSettings } from '@/contexts/SettingsContext';
import type { Language } from '@/lib/i18nCore';

interface Profile {
  level: number;
  xp: number;
  current_level_xp: number;
  next_level_xp: number;
  observations_count: number;
  species_count: number;
  quiz_count: number;
  quiz_mean_score: number | null;
  avatar: string | null;
  language?: Language | '';
}

interface ProfileState {
  profile: Profile | null;
  avatar: { full?: string; bubble?: string };
}

interface ProfileMethods {
  fetchProfile: () => Promise<void>;
  updateAvatarAsync: (avatarName: string) => Promise<void>;
  maybeSelectCharacter: (router: any) => void;
}

interface ProfileContextType {
  profileState: ProfileState;
  profileMethods: ProfileMethods;
}

const UserProfileContext = createContext<ProfileContextType | undefined>(undefined);

type ProfileAction = { type: 'SET_PROFILE'; profile: Profile | null };

const profileReducer = (prevState: ProfileState, action: ProfileAction): ProfileState => {
  switch (action.type) {
    case 'SET_PROFILE':
      return {
        ...prevState,
        profile: action.profile,
        avatar: action.profile?.avatar ? AVATAR_PATHS[action.profile.avatar] || {} : {},
      };

    default:
      return prevState;
  }
};

const initialState: ProfileState = {
  profile: null,
  avatar: {},
};

export function UserProfileProvider({ children }: { children: ReactNode }) {
  const { authState } = useAuth();
  const { syncProfileLanguage } = useSettings();
  const [profileState, dispatch] = useReducer(profileReducer, initialState);
  const profileRef = useRef<Profile | null>(profileState.profile);
  profileRef.current = profileState.profile;
  const syncProfileLanguageRef = useRef(syncProfileLanguage);
  syncProfileLanguageRef.current = syncProfileLanguage;

  // Clear cached profile when the user signs out or loses authentication
  useEffect(() => {
    if (!authState.isLoading && !authState.userToken) {
      dispatch({ type: 'SET_PROFILE', profile: null });
    }
  }, [authState.isLoading, authState.userToken]);

  // Decoupled from profileState.profile via ref so profileMethods stays referentially stable
  const profileMethods = useMemo<ProfileMethods>(
    () => ({
      fetchProfile: async () => {
        try {
          const response = await api.get<Profile>(endpoints.profile.get);
          dispatch({ type: 'SET_PROFILE', profile: response.data });
          syncProfileLanguageRef.current(response.data?.language);
        } catch (error) {
          console.error(error);
          if (axios.isAxiosError(error) && error.response?.status === 401) {
            dispatch({ type: 'SET_PROFILE', profile: null });
          }
        }
      },

      updateAvatarAsync: async (avatarName: string) => {
        const formData = new FormData();
        formData.append('avatar', avatarName);
        const response = await api.patch<Profile>(endpoints.profile.update, formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        dispatch({ type: 'SET_PROFILE', profile: response.data });
      },

      maybeSelectCharacter: (router: any) => {
        if (profileRef.current !== null && !profileRef.current.avatar) {
          router.replace('/character');
        }
      },
    }),
    []
  );

  const value = useMemo<ProfileContextType>(
    () => ({ profileState, profileMethods }),
    [profileState, profileMethods]
  );

  return (
    <UserProfileContext.Provider value={value}>
      {children}
    </UserProfileContext.Provider>
  );
}

export function useUserProfile() {
  const context = useContext(UserProfileContext);
  if (!context) {
    throw new Error('useUserProfile must be used within a UserProfileProvider');
  }
  return context;
}
