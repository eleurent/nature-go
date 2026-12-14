'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useSettings } from '@/contexts/SettingsContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import {
  clearOfflineFieldGuideCache,
  getOfflineCacheMeta,
  isOfflineCacheSupported,
  OfflineCacheMeta,
  OfflineSyncProgress,
  syncFieldGuideOffline,
} from '@/lib/offlineCache';
import { Language, useT } from '@/lib/i18n';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { EASE_FOLIO, SPRING_TACTILE, useSkipEntrance } from '@/lib/motion';

function ToggleSwitch({
  checked,
  onToggle,
  label,
  disabled = false,
}: {
  checked: boolean;
  onToggle: () => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled}
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={`relative w-12 h-7 rounded-full p-0.5 flex items-center flex-shrink-0 border transition-colors duration-200 disabled:opacity-45 disabled:cursor-not-allowed ${
        checked
          ? 'bg-oxblood border-oxblood-dark justify-end'
          : 'bg-ink/10 border-ink/25 justify-start'
      }`}
    >
      <motion.span
        layout
        transition={SPRING_TACTILE}
        className="w-5 h-5 rounded-full bg-vellum-tint shadow-sm border border-ink/15"
      />
    </button>
  );
}

const LANGUAGE_OPTIONS: { value: Language; labelKey: 'settings.languageEnglish' | 'settings.languageFrench' }[] = [
  { value: 'en', labelKey: 'settings.languageEnglish' },
  { value: 'fr', labelKey: 'settings.languageFrench' },
];

export default function SettingsPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { settings, setAutoPlayAudio, setBrowserNotifications, setLanguage } = useSettings();
  const { t, language, formatRelativeTime } = useT();
  const skipEntrance = useSkipEntrance();
  const isOnline = useOnlineStatus();
  const [supportsBrowserNotifs, setSupportsBrowserNotifs] = useState(false);
  const [notifPermission, setNotifPermission] = useState<NotificationPermission | 'unsupported'>(
    'default'
  );
  const [offlineSupported, setOfflineSupported] = useState(true);
  const [cacheMeta, setCacheMeta] = useState<OfflineCacheMeta | null>(null);
  const [isSyncingOffline, setIsSyncingOffline] = useState(false);
  const [isClearingOffline, setIsClearingOffline] = useState(false);
  const [syncProgress, setSyncProgress] = useState<OfflineSyncProgress | null>(null);
  const [offlineError, setOfflineError] = useState<string | null>(null);
  const [offlineNotice, setOfflineNotice] = useState<string | null>(null);

  useEffect(() => {
    const supported = isOfflineCacheSupported();
    setOfflineSupported(supported);
    if (!supported) return;

    let cancelled = false;
    getOfflineCacheMeta().then((meta) => {
      if (!cancelled) setCacheMeta(meta);
    });
    return () => {
      cancelled = true;
    };
  }, [language]);

  useEffect(() => {
    const supported = typeof window !== 'undefined' && 'Notification' in window;
    setSupportsBrowserNotifs(supported);
    if (supported) {
      setNotifPermission(window.Notification.permission);
      if (window.Notification.permission === 'denied' && settings.browserNotifications) {
        setBrowserNotifications(false);
      }
    } else {
      setNotifPermission('unsupported');
    }
  }, [settings.browserNotifications, setBrowserNotifications]);

  useEffect(() => {
    if (!authState.isLoading && !authState.userToken) {
      router.replace('/');
    }
  }, [authState.isLoading, authState.userToken, router]);

  if (authState.isLoading || !authState.userToken) return null;

  const isDenied = notifPermission === 'denied';

  const handleLanguageChange = (nextLang: Language) => {
    if (nextLang === language) return;
    setLanguage(nextLang);
    // Changing language clears the offline field guide cache so old-language copies aren't served
    setCacheMeta(null);
    setOfflineNotice(null);
    setOfflineError(null);
  };

  const handleToggleBrowserNotifications = async () => {
    if (!settings.browserNotifications && supportsBrowserNotifs) {
      if (window.Notification.permission === 'default') {
        const result = await window.Notification.requestPermission();
        setNotifPermission(result);
        if (result !== 'granted') {
          setBrowserNotifications(false);
          return;
        }
      } else if (window.Notification.permission === 'denied') {
        setNotifPermission('denied');
        setBrowserNotifications(false);
        return;
      }
    }
    setBrowserNotifications(!settings.browserNotifications);
  };

  const handleSyncOfflineGuide = async () => {
    if (isSyncingOffline || isClearingOffline) return;
    setOfflineError(null);
    setOfflineNotice(null);
    setIsSyncingOffline(true);
    setSyncProgress({ phase: 'lists', completed: 0, total: 0, mediaCount: 0 });
    try {
      const meta = await syncFieldGuideOffline((progress) => {
        setSyncProgress(progress);
      });
      setCacheMeta(meta);
      setOfflineNotice(
        meta.speciesCount === 0
          ? t('settings.offlineUpdatedEmpty')
          : t('settings.offlineSavedCount', { count: meta.speciesCount })
      );
    } catch (err) {
      setOfflineError(
        err instanceof Error
          ? err.message
          : t('settings.offlineDownloadError')
      );
    } finally {
      setIsSyncingOffline(false);
      setSyncProgress(null);
    }
  };

  const handleClearOfflineGuide = async () => {
    if (isSyncingOffline || isClearingOffline) return;
    setOfflineError(null);
    setOfflineNotice(null);
    setIsClearingOffline(true);
    try {
      await clearOfflineFieldGuideCache();
      setCacheMeta(null);
      setOfflineNotice(t('settings.offlineCleared'));
    } catch {
      setOfflineError(t('settings.offlineClearError'));
    } finally {
      setIsClearingOffline(false);
    }
  };

  const offlineStatusText = cacheMeta
    ? t('settings.offlineStatus', {
        count: cacheMeta.speciesCount,
        time: formatRelativeTime(cacheMeta.lastSyncedAt),
      })
    : t('settings.offlineNotDownloaded');

  const progressText =
    syncProgress?.phase === 'lists'
      ? t('settings.offlineFetchingLists')
      : syncProgress && syncProgress.total > 0
        ? t('settings.offlineSavingProgress', {
            completed: syncProgress.completed,
            total: syncProgress.total,
          })
        : t('settings.offlineSaving');

  const progressPercent =
    syncProgress && syncProgress.total > 0
      ? Math.min(100, Math.round((syncProgress.completed / syncProgress.total) * 100))
      : 0;

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar onBack={() => router.back()} />

      <div className="max-w-lg mx-auto px-5 pt-5">
        <header className="text-center mb-7">
          <h1 className="text-[30px] font-old-standard tracking-[0.14em] uppercase text-ink leading-none">
            {t('settings.title')}
          </h1>
          <RuleDivider className="mt-3" width="sm" />
        </header>

        {/* Clean hairline-ruled preferences directly on rag paper */}
        <motion.div
          initial={skipEntrance ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.38, ease: EASE_FOLIO }}
          className="border-y border-ink/18 divide-y divide-ink/12"
        >
          {/* Language switcher */}
          <section aria-labelledby="language-heading" className="py-5">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div className="flex-1 min-w-[200px]">
                <h2
                  id="language-heading"
                  className="font-garamond font-medium text-[19px] text-ink leading-snug"
                >
                  {t('settings.languageTitle')}
                </h2>
                <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                  {t('settings.languageDescription')}
                </p>
              </div>
              <div
                role="group"
                aria-labelledby="language-heading"
                className="inline-flex items-center rounded-[3px] border border-ink/22 bg-vellum-tint/60 p-0.5 flex-shrink-0 self-center"
              >
                {LANGUAGE_OPTIONS.map((opt) => {
                  const active = language === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => handleLanguageChange(opt.value)}
                      aria-pressed={active}
                      className={`px-3.5 py-1.5 rounded-[2px] text-sm font-garamond transition-colors ${
                        active
                          ? 'bg-oxblood text-vellum-tint font-medium shadow-sm'
                          : 'text-ink-soft hover:text-ink'
                      }`}
                    >
                      {t(opt.labelKey)}
                    </button>
                  );
                })}
              </div>
            </div>
          </section>

          <div className="flex items-center justify-between gap-4 py-5">
            <div>
              <p className="font-garamond font-medium text-[19px] text-ink leading-snug">
                {t('settings.autoPlayTitle')}
              </p>
              <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                {t('settings.autoPlayDescription')}
              </p>
            </div>
            <ToggleSwitch
              checked={settings.autoPlayAudio}
              onToggle={() => setAutoPlayAudio(!settings.autoPlayAudio)}
              label={t('settings.autoPlayTitle')}
            />
          </div>

          {supportsBrowserNotifs && (
            <div className="py-5">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="font-garamond font-medium text-[19px] text-ink leading-snug">
                    {t('settings.browserNotifsTitle')}
                  </p>
                  <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                    {t('settings.browserNotifsDescription')}
                  </p>
                </div>
                <ToggleSwitch
                  checked={!isDenied && settings.browserNotifications}
                  onToggle={handleToggleBrowserNotifications}
                  disabled={isDenied}
                  label={t('settings.browserNotifsTitle')}
                />
              </div>
              {isDenied && (
                <p role="status" className="mt-2.5 text-sm font-garamond text-madder leading-snug">
                  {t('settings.browserNotifsDenied')}
                </p>
              )}
            </div>
          )}

          <section aria-labelledby="offline-guide-heading" className="py-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2
                  id="offline-guide-heading"
                  className="font-garamond font-medium text-[19px] text-ink leading-snug"
                >
                  {t('settings.offlineGuideTitle')}
                </h2>
                <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                  {t('settings.offlineGuideDescription')}
                </p>
              </div>
            </div>

            <p className="mt-3 text-sm font-garamond text-ink-soft tabular-nums">
              {offlineSupported ? offlineStatusText : t('settings.offlineUnavailable')}
            </p>

            {isSyncingOffline && (
              <div className="mt-3 space-y-1.5" role="status" aria-live="polite">
                <p className="text-sm font-garamond italic text-ink-soft tabular-nums">
                  {progressText}
                </p>
                {syncProgress && syncProgress.total > 0 && (
                  <div className="h-1.5 w-full rounded-full bg-vellum-deep overflow-hidden">
                    <div
                      className="h-full rounded-full bg-oxblood transition-all duration-200"
                      style={{ width: `${Math.max(4, progressPercent)}%` }}
                    />
                  </div>
                )}
              </div>
            )}

            {offlineError && (
              <p role="alert" className="mt-2.5 text-sm font-garamond text-madder leading-snug">
                {offlineError}
              </p>
            )}

            {offlineNotice && !offlineError && !isSyncingOffline && (
              <p role="status" className="mt-2.5 text-sm font-garamond italic text-verdigris leading-snug">
                {offlineNotice}
              </p>
            )}

            {!isOnline && offlineSupported && (
              <p className="mt-2 text-xs font-garamond italic text-ink-muted">
                {t('settings.offlineBanner')}
              </p>
            )}

            {offlineSupported && (
              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={handleSyncOfflineGuide}
                  disabled={isSyncingOffline || isClearingOffline || !isOnline}
                  className="btn-primary text-sm py-2 px-4 disabled:opacity-45 disabled:cursor-not-allowed"
                >
                  {isSyncingOffline
                    ? t('settings.offlineDownloading')
                    : cacheMeta
                      ? t('settings.offlineUpdate')
                      : t('settings.offlineDownload')}
                </button>

                {cacheMeta && (
                  <button
                    type="button"
                    onClick={handleClearOfflineGuide}
                    disabled={isSyncingOffline || isClearingOffline}
                    className="btn-secondary text-sm py-2 px-4 disabled:opacity-45 disabled:cursor-not-allowed"
                  >
                    {isClearingOffline ? t('settings.offlineClearing') : t('settings.offlineClear')}
                  </button>
                )}
              </div>
            )}
          </section>
        </motion.div>
      </div>
    </div>
  );
}
