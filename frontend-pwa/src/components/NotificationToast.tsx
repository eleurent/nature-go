'use client';

import React, { useEffect } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import PosterIcon from '@/components/PosterIcon';
import { CloseIcon, NotificationTypeIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO } from '@/lib/motion';
import { useT } from '@/lib/i18n';
import {
  GameNotification,
  getNotificationTarget,
  useNotifications,
} from '@/contexts/NotificationContext';

function ToastEmblem({ notification }: { notification: GameNotification }) {
  const { t } = useT();
  if (
    notification.notification_type === 'badge_unlocked' &&
    notification.data?.poster_id
  ) {
    return (
      <PosterIcon
        posterId={notification.data.poster_id}
        posterName={notification.data.poster_name || t('poster.title')}
        level={notification.data.new_level || 'Bronze'}
        seenCount={notification.data.seen_count ?? 1}
        totalCount={notification.data.total_count ?? 1}
        size={40}
        showLabel={false}
      />
    );
  }

  return (
    <div className="w-10 h-10 rounded-full bg-vellum-deep/80 border border-ink/15 flex items-center justify-center flex-shrink-0">
      <NotificationTypeIcon type={notification.notification_type} size={19} />
    </div>
  );
}

function SingleToast({ notification }: { notification: GameNotification }) {
  const router = useRouter();
  const { t } = useT();
  const { dismissToast, markAsRead } = useNotifications();

  useEffect(() => {
    const timer = setTimeout(() => {
      dismissToast(notification.id);
    }, 5500);
    return () => clearTimeout(timer);
  }, [notification.id, dismissToast]);

  const handleOpen = async () => {
    await markAsRead([notification.id]);
    const target = getNotificationTarget(notification);
    if (target) {
      router.push(target);
    }
  };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: -20, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -14, scale: 0.97 }}
      transition={{ duration: 0.32, ease: EASE_FOLIO }}
      role="status"
      aria-live="polite"
      className="pointer-events-auto relative overflow-hidden flex items-center gap-2 px-4 py-3 rounded-xl folio-card-solid"
    >
      <div className="absolute left-0 top-0 bottom-0 w-1 bg-oxblood/85" aria-hidden="true" />
      <button
        type="button"
        onClick={handleOpen}
        className="flex-1 min-w-0 flex items-center gap-3 text-left rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-oxblood"
      >
        <ToastEmblem notification={notification} />
        <div className="flex-1 min-w-0">
          <p className="font-garamond font-semibold text-base text-ink leading-snug truncate">
            {notification.title}
          </p>
          {notification.message && (
            <p className="font-garamond text-sm text-ink-soft leading-snug line-clamp-2 mt-0.5">
              {notification.message}
            </p>
          )}
        </div>
      </button>
      <button
        type="button"
        aria-label={t('notifications.dismissToastAria')}
        onClick={() => dismissToast(notification.id)}
        className="text-ink-muted hover:text-ink p-1.5 rounded-full hover:bg-ink/5 transition-colors flex-shrink-0"
      >
        <CloseIcon size={14} />
      </button>
    </motion.div>
  );
}

export default function NotificationToast() {
  const pathname = usePathname();
  const { activeToasts } = useNotifications();

  if (pathname?.startsWith('/notifications')) {
    return null;
  }

  const visible = activeToasts.slice(0, 1);

  return (
    <div
      className="fixed left-0 right-0 z-40 flex flex-col items-center gap-2 px-4 pointer-events-none"
      style={{ top: 'max(env(safe-area-inset-top, 12px), 12px)' }}
    >
      <div className="w-full max-w-sm space-y-2">
        <AnimatePresence mode="popLayout">
          {visible.map((notif) => (
            <SingleToast key={notif.id} notification={notif} />
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}
