'use client';

import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useMemo,
  useRef,
  ReactNode,
} from 'react';
import {
  detectBrowserLanguage,
  isSupportedLanguage,
  Language,
  SETTINGS_STORAGE_KEY,
  setCurrentLanguage,
} from '@/lib/i18nCore';
import { api, endpoints, setApiLanguage } from '@/lib/api';
import { storage } from '@/lib/storage';
import { clearOfflineFieldGuideCache } from '@/lib/offlineCache';

interface SettingsState {
  autoPlayAudio: boolean;
  browserNotifications: boolean;
  language: Language;
}

interface StoredSettings extends Partial<SettingsState> {
  languageExplicit?: boolean;
}

interface SettingsContextType {
  settings: SettingsState;
  language: Language;
  setAutoPlayAudio: (enabled: boolean) => void;
  setBrowserNotifications: (enabled: boolean) => void;
  setLanguage: (lang: Language) => void;
  syncProfileLanguage: (profileLang?: string | null) => void;
}

const DEFAULT_SETTINGS: SettingsState = {
  autoPlayAudio: true,
  browserNotifications: false,
  language: 'en',
};

const SettingsContext = createContext<SettingsContextType | undefined>(undefined);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<SettingsState>(DEFAULT_SETTINGS);
  const [loaded, setLoaded] = useState(false);
  const hasExplicitLanguageRef = useRef(false);

  useEffect(() => {
    let resolvedLang: Language = detectBrowserLanguage();
    let explicit = false;
    let nextSettings: SettingsState = {
      ...DEFAULT_SETTINGS,
      language: resolvedLang,
    };

    try {
      const stored = localStorage.getItem(SETTINGS_STORAGE_KEY);
      if (stored) {
        const parsed = JSON.parse(stored) as StoredSettings;
        // Only trust a stored language if it was explicitly chosen (ignore missing or languageExplicit: false)
        if (parsed.languageExplicit !== false && isSupportedLanguage(parsed.language)) {
          resolvedLang = parsed.language;
          explicit = true;
        }
        nextSettings = {
          autoPlayAudio:
            typeof parsed.autoPlayAudio === 'boolean'
              ? parsed.autoPlayAudio
              : DEFAULT_SETTINGS.autoPlayAudio,
          browserNotifications:
            typeof parsed.browserNotifications === 'boolean'
              ? parsed.browserNotifications
              : DEFAULT_SETTINGS.browserNotifications,
          language: resolvedLang,
        };
      }
    } catch {
      // Ignore malformed localStorage entries
    }

    hasExplicitLanguageRef.current = explicit;
    setApiLanguage(resolvedLang);
    setSettings(nextSettings);
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (!loaded) return;
    setApiLanguage(settings.language);
    try {
      const payload: StoredSettings = {
        autoPlayAudio: settings.autoPlayAudio,
        browserNotifications: settings.browserNotifications,
        languageExplicit: hasExplicitLanguageRef.current,
        ...(hasExplicitLanguageRef.current ? { language: settings.language } : {}),
      };
      localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(payload));
    } catch {
      // Ignore storage quota errors
    }
  }, [settings, loaded]);

  const setAutoPlayAudio = useCallback((enabled: boolean) => {
    setSettings((prev) => ({ ...prev, autoPlayAudio: enabled }));
  }, []);

  const setBrowserNotifications = useCallback((enabled: boolean) => {
    setSettings((prev) => ({ ...prev, browserNotifications: enabled }));
  }, []);

  const setLanguage = useCallback((lang: Language) => {
    const wasExplicit = hasExplicitLanguageRef.current;
    hasExplicitLanguageRef.current = true;
    setApiLanguage(lang);
    setCurrentLanguage(lang);
    setSettings((prev) => {
      if (wasExplicit && prev.language === lang) return prev;
      return { ...prev, language: lang };
    });

    // Clear offline guide cache so cached copies don't stay stuck in the old language
    clearOfflineFieldGuideCache().catch(() => {});

    // Persist preference to authenticated user's profile (best-effort)
    if (storage.get('userToken')) {
      api.patch(endpoints.profile.update, { language: lang }).catch(() => {});
    }
  }, []);

  const syncProfileLanguage = useCallback((profileLang?: string | null) => {
    if (hasExplicitLanguageRef.current) return;
    if (!profileLang || !isSupportedLanguage(profileLang)) {
      const detected = detectBrowserLanguage();
      setApiLanguage(detected);
      setSettings((prev) => {
        if (prev.language === detected) return prev;
        return { ...prev, language: detected };
      });
      return;
    }

    setApiLanguage(profileLang);
    setSettings((prev) => {
      if (prev.language === profileLang) return prev;
      return { ...prev, language: profileLang };
    });
  }, []);

  const value = useMemo<SettingsContextType>(
    () => ({
      settings,
      language: settings.language,
      setAutoPlayAudio,
      setBrowserNotifications,
      setLanguage,
      syncProfileLanguage,
    }),
    [
      settings,
      setAutoPlayAudio,
      setBrowserNotifications,
      setLanguage,
      syncProfileLanguage,
    ]
  );

  return (
    <SettingsContext.Provider value={value}>
      {children}
    </SettingsContext.Provider>
  );
}

export function useSettings() {
  const context = useContext(SettingsContext);
  if (!context) {
    throw new Error('useSettings must be used within a SettingsProvider');
  }
  return context;
}
