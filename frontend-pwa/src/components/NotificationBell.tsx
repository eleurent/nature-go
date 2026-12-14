'use client';

import React from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { motion, AnimatePresence } from 'framer-motion';
import { useNotifications } from '@/contexts/NotificationContext';
import { SPRING_TACTILE } from '@/lib/motion';
import { useT } from '@/lib/i18n';

interface NotificationBellProps {
  className?: string;
  subtle?: boolean;
}

export default function NotificationBell({ className = '', subtle = false }: NotificationBellProps) {
  const { unreadCount } = useNotifications();
  const { t } = useT();

  return (
    <motion.div whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.93 }} transition={SPRING_TACTILE}>
      <Link
        href="/notifications"
        aria-label={
          unreadCount > 0
            ? t('notifications.bellUnreadAria', { count: unreadCount })
            : t('notifications.bellAria')
        }
        className={`relative inline-flex items-center justify-center rounded-full transition-colors ${
          subtle
            ? 'w-9 h-9 hover:bg-ink/5'
            : 'w-10 h-10 border border-ink/25 hover:border-oxblood/45 hover:bg-ink/[0.03]'
        } ${className}`}
      >
        <Image
          src="/images/bell.png"
          alt=""
          width={subtle ? 22 : 24}
          height={subtle ? 22 : 24}
          priority
          className="object-contain opacity-90"
        />
        <AnimatePresence initial={false}>
          {unreadCount > 0 && (
            <motion.span
              key="badge"
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0, opacity: 0 }}
              transition={SPRING_TACTILE}
              className="absolute -top-0.5 -right-0.5 min-w-[17px] h-[17px] px-1 rounded-full bg-oxblood text-vellum-tint text-[10px] font-garamond font-semibold tabular-nums flex items-center justify-center ring-2 ring-vellum-warm"
            >
              {unreadCount > 9 ? '9+' : unreadCount}
            </motion.span>
          )}
        </AnimatePresence>
      </Link>
    </motion.div>
  );
}
