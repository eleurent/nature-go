'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useSettings } from '@/contexts/SettingsContext';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { EASE_FOLIO, SPRING_TACTILE } from '@/lib/motion';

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

export default function SettingsPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { settings, setAutoPlayAudio, setBrowserNotifications } = useSettings();
  const [supportsBrowserNotifs, setSupportsBrowserNotifs] = useState(false);
  const [notifPermission, setNotifPermission] = useState<NotificationPermission | 'unsupported'>(
    'default'
  );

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

  return (
    <div className="page-background min-h-screen pb-12">
      <TopBar onBack={() => router.back()} />

      <div className="max-w-lg mx-auto px-5 pt-5">
        <header className="text-center mb-7">
          <h1 className="text-[30px] font-old-standard tracking-[0.14em] uppercase text-ink leading-none">
            Settings
          </h1>
          <RuleDivider className="mt-3" width="sm" />
        </header>

        {/* Clean hairline-ruled preferences directly on rag paper */}
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.38, ease: EASE_FOLIO }}
          className="border-y border-ink/18 divide-y divide-ink/12"
        >
          <div className="flex items-center justify-between gap-4 py-5">
            <div>
              <p className="font-garamond font-medium text-[19px] text-ink leading-snug">
                Auto-play audio descriptions
              </p>
              <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                Play spoken field notes automatically when opening a species
              </p>
            </div>
            <ToggleSwitch
              checked={settings.autoPlayAudio}
              onToggle={() => setAutoPlayAudio(!settings.autoPlayAudio)}
              label="Auto-play audio descriptions"
            />
          </div>

          {supportsBrowserNotifs && (
            <div className="py-5">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="font-garamond font-medium text-[19px] text-ink leading-snug">
                    Browser notifications
                  </p>
                  <p className="text-[15px] text-ink-soft font-garamond italic mt-0.5">
                    Show device alerts when new dispatches arrive
                  </p>
                </div>
                <ToggleSwitch
                  checked={!isDenied && settings.browserNotifications}
                  onToggle={handleToggleBrowserNotifications}
                  disabled={isDenied}
                  label="Browser notifications"
                />
              </div>
              {isDenied && (
                <p role="status" className="mt-2.5 text-sm font-garamond text-madder leading-snug">
                  Notifications are blocked for this site. To turn them on, allow notifications for Nature GO in your browser or device site settings and reload this page.
                </p>
              )}
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
