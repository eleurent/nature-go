'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import {
  GameNotification,
  getNotificationTarget,
  useNotifications,
} from '@/contexts/NotificationContext';
import PosterIcon from '@/components/PosterIcon';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { EnvelopeIcon, NotificationTypeIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, SPRING_TACTILE, useSkipEntrance } from '@/lib/motion';
import { useT } from '@/lib/i18n';

type FilterTab = 'all' | 'unread' | 'achievements' | 'discoveries';

function NotificationEmblem({ notif }: { notif: GameNotification }) {
  const { t } = useT();
  if (notif.notification_type === 'badge_unlocked' && notif.data?.poster_id) {
    return (
      <PosterIcon
        posterId={notif.data.poster_id}
        posterName={notif.data.poster_name || t('poster.title')}
        level={notif.data.new_level || 'Bronze'}
        seenCount={notif.data.seen_count ?? 1}
        totalCount={notif.data.total_count ?? 1}
        size={44}
        showLabel={false}
      />
    );
  }

  return (
    <div className="w-11 h-11 rounded-full bg-vellum-deep/65 border border-ink/18 flex items-center justify-center flex-shrink-0">
      <NotificationTypeIcon type={notif.notification_type} size={20} />
    </div>
  );
}

export default function NotificationsPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { t, language, formatRelativeTime } = useT();
  const skipEntrance = useSkipEntrance();
  const {
    notifications,
    unreadCount,
    isLoading,
    fetchNotifications,
    markAsRead,
    markAllAsRead,
    deleteNotification,
  } = useNotifications();
  const [filter, setFilter] = useState<FilterTab>('all');

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    fetchNotifications();
  }, [authState.isLoading, authState.userToken, language, router, fetchNotifications]);

  if (authState.isLoading || !authState.userToken) return null;

  const filtered = notifications.filter((n) => {
    if (filter === 'unread') return !n.is_read;
    if (filter === 'achievements') {
      return (
        n.notification_type === 'level_up' ||
        n.notification_type === 'badge_unlocked' ||
        n.notification_type === 'milestone'
      );
    }
    if (filter === 'discoveries') {
      return (
        n.notification_type === 'new_species' ||
        n.notification_type === 'quiz_completed'
      );
    }
    return true;
  });

  const handleItemClick = async (notif: GameNotification) => {
    if (!notif.is_read) {
      await markAsRead([notif.id]);
    }
    const target = getNotificationTarget(notif);
    if (target && target !== '/notifications') {
      router.push(target);
    }
  };

  const tabs: { key: FilterTab; label: string }[] = [
    { key: 'all', label: t('notifications.tabAll') },
    {
      key: 'unread',
      label:
        unreadCount > 0
          ? t('notifications.tabUnreadCount', { count: unreadCount })
          : t('notifications.tabUnread'),
    },
    { key: 'achievements', label: t('notifications.tabBadges') },
    { key: 'discoveries', label: t('notifications.tabField') },
  ];

  return (
    <div className="page-background min-h-screen pb-14">
      <TopBar
        onBack={() => router.back()}
        rightSlot={
          unreadCount > 0 ? (
            <button
              onClick={markAllAsRead}
              className="font-garamond text-sm text-oxblood font-medium hover:underline underline-offset-4 whitespace-nowrap"
            >
              {t('notifications.markAllRead')}
            </button>
          ) : undefined
        }
      />

      <div className="max-w-lg mx-auto px-5 pt-5">
        <header className="text-center mb-6">
          <h1 className="text-[30px] font-old-standard tracking-[0.14em] uppercase text-ink leading-none">
            {t('notifications.title')}
          </h1>
          <RuleDivider className="my-3" width="sm" />
          <p className="text-base font-garamond italic text-ink-soft">
            {t('notifications.subtitle')}
          </p>
        </header>

        {/* Book-chapter underlined filter tabs with gliding oxblood ink rule */}
        <div className="grid grid-cols-4 border-b border-ink/15 mb-4">
          {tabs.map((tab) => {
            const active = filter === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setFilter(tab.key)}
                className={`relative pb-2.5 text-[15px] font-garamond transition-colors text-center truncate ${
                  active ? 'text-oxblood font-semibold' : 'text-ink-muted hover:text-ink'
                }`}
              >
                <span>{tab.label}</span>
                {active && (
                  <motion.span
                    layoutId="dispatchFilterUnderline"
                    transition={SPRING_TACTILE}
                    className="absolute left-2 right-2 -bottom-[1px] h-[2px] bg-oxblood"
                  />
                )}
              </button>
            );
          })}
        </div>

        {isLoading && notifications.length === 0 ? (
          <div className="flex justify-center py-16">
            <LoadingSpinner label={t('notifications.loading')} />
          </div>
        ) : filtered.length === 0 ? (
          <motion.div
            initial={skipEntrance ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className="py-12 px-4 text-center"
          >
            <div className="w-12 h-12 rounded-full border border-ink/20 mx-auto mb-3 flex items-center justify-center">
              <EnvelopeIcon size={21} className="text-ink-muted" />
            </div>
            <p className="font-old-standard text-lg text-ink">
              {filter === 'unread' ? t('notifications.emptyUnread') : t('notifications.emptyAll')}
            </p>
            <p className="font-garamond italic text-base text-ink-soft mt-1.5">
              {t('notifications.emptyHint')}
            </p>
          </motion.div>
        ) : (
          /* Editorial ledger entries separated by fine ink hairlines directly on paper */
          <ul className="divide-y divide-ink/12">
            <AnimatePresence initial={false}>
              {filtered.map((notif, i) => (
                <motion.li
                  key={notif.id}
                  layout
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, x: -20, height: 0 }}
                  transition={{ duration: 0.3, delay: Math.min(i * 0.04, 0.2), ease: EASE_FOLIO }}
                  className={`relative py-4 px-3 -mx-3 transition-colors ${
                    notif.is_read
                      ? 'opacity-80 hover:opacity-100 hover:bg-vellum-tint/30'
                      : 'bg-vellum-tint/45 hover:bg-vellum-tint/70'
                  }`}
                >
                  {!notif.is_read && (
                    <div
                      className="absolute left-0 top-3 bottom-3 w-[2.5px] bg-oxblood"
                      aria-hidden="true"
                    />
                  )}

                  <div className="pl-1">
                    <button
                      type="button"
                      onClick={() => handleItemClick(notif)}
                      className="w-full text-left flex items-start gap-3.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-oxblood"
                    >
                      <NotificationEmblem notif={notif} />

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          {!notif.is_read && (
                            <span
                              className="w-1.5 h-1.5 rounded-full bg-oxblood flex-shrink-0"
                              aria-label={t('notifications.unreadDotAria')}
                            />
                          )}
                          <h2 className="font-garamond font-semibold text-[18px] text-ink leading-snug truncate">
                            {notif.title}
                          </h2>
                        </div>

                        {notif.message && (
                          <p className="font-garamond text-[16px] text-ink-soft leading-snug mt-0.5">
                            {notif.message}
                          </p>
                        )}
                      </div>
                    </button>

                    <div className="flex items-center justify-between mt-2 pl-[58px]">
                      <span className="text-xs font-garamond italic text-ink-muted">
                        {formatRelativeTime(notif.created_at, {
                          capitalized: true,
                          fallbackShortDate: true,
                        })}
                      </span>
                      <div className="flex items-center gap-4">
                        {!notif.is_read && (
                          <button
                            type="button"
                            onClick={() => markAsRead([notif.id])}
                            className="text-xs font-garamond font-medium text-oxblood hover:underline underline-offset-2"
                          >
                            {t('notifications.markRead')}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => deleteNotification(notif.id)}
                          aria-label={t('notifications.deleteAria', { title: notif.title })}
                          className="text-xs font-garamond text-ink-muted hover:text-madder transition-colors"
                        >
                          {t('common.remove')}
                        </button>
                      </div>
                    </div>
                  </div>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
      </div>
    </div>
  );
}
