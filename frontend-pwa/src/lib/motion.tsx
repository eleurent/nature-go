'use client';

import React, { ReactNode, useEffect, useRef } from 'react';
import { usePathname } from 'next/navigation';
import {
  MotionConfig,
  type Variants,
  type Transition,
} from 'framer-motion';

// Physical, unhurried ease inspired by turning heavy cotton rag folio pages
export const EASE_FOLIO: [number, number, number, number] = [0.22, 1, 0.36, 1];

export const SPRING_TACTILE: Transition = {
  type: 'spring',
  stiffness: 420,
  damping: 32,
  mass: 0.8,
};

export const PAGE_TRANSITION: Transition = {
  duration: 0.38,
  ease: EASE_FOLIO,
};

export const folioContainer: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      staggerChildren: 0.05,
      delayChildren: 0.04,
    },
  },
};

export const folioItem: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.38,
      ease: EASE_FOLIO,
    },
  },
};

export const plateReveal: Variants = {
  hidden: { opacity: 0, scale: 0.96, y: 8 },
  visible: {
    opacity: 1,
    scale: 1,
    y: 0,
    transition: {
      duration: 0.48,
      ease: EASE_FOLIO,
    },
  },
};

export const modalBackdrop: Variants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0.22 } },
  exit: { opacity: 0, transition: { duration: 0.18 } },
};

export const modalCard: Variants = {
  hidden: { opacity: 0, scale: 0.95, y: 14 },
  visible: {
    opacity: 1,
    scale: 1,
    y: 0,
    transition: { duration: 0.32, ease: EASE_FOLIO },
  },
  exit: {
    opacity: 0,
    scale: 0.97,
    y: 10,
    transition: { duration: 0.2, ease: EASE_FOLIO },
  },
};

const normalizePathname = (value: string | null | undefined): string => {
  if (!value) return '/';
  const trimmed = value.replace(/\/+$/, '');
  return trimmed || '/';
};

// Track browser back/forward (popstate) restorations without overriding Framer Motion's
// internal PresenceContext (changing PresenceContext from null to non-null violates
// React's Rules of Hooks inside Framer Motion's usePresence / AnimatePresence).
let historyRestoreActive = false;
let historyRestoreOriginPath: string | null = null;
let historyRestoreFallbackTimer: ReturnType<typeof setTimeout> | null = null;

function clearHistoryRestoreTimer() {
  if (historyRestoreFallbackTimer !== null) {
    clearTimeout(historyRestoreFallbackTimer);
    historyRestoreFallbackTimer = null;
  }
}

function resetHistoryRestore() {
  clearHistoryRestoreTimer();
  historyRestoreActive = false;
  historyRestoreOriginPath = null;
}

/**
 * Returns true if the component mounted during a browser back/forward restoration
 * (or if `forceSkip` is true). Locked on initial mount so animations never flicker
 * or re-trigger mid-render.
 */
export function useSkipEntrance(forceSkip = false): boolean {
  const skipRef = useRef<boolean | null>(null);
  if (skipRef.current === null) {
    skipRef.current = forceSkip || historyRestoreActive;
  }
  return skipRef.current;
}

export function MotionProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const pathnameRef = useRef(pathname);
  pathnameRef.current = pathname;

  useEffect(() => {
    const handlePopState = () => {
      const originPath = normalizePathname(pathnameRef.current);
      const targetPath = normalizePathname(window.location.pathname);

      historyRestoreOriginPath = originPath;
      historyRestoreActive = true;
      clearHistoryRestoreTimer();

      // Same-pathname popstate (e.g. query/hash change) settles quickly; cross-route
      // popstate resets on the frame after pathname commits, with a fallback timeout.
      const timeoutMs = targetPath === originPath ? 140 : 350;
      historyRestoreFallbackTimer = setTimeout(resetHistoryRestore, timeoutMs);
    };

    window.addEventListener('popstate', handlePopState, true);
    return () => {
      window.removeEventListener('popstate', handlePopState, true);
      resetHistoryRestore();
    };
  }, []);

  useEffect(() => {
    if (!historyRestoreActive) return;

    const currentPath = normalizePathname(pathname);
    if (historyRestoreOriginPath !== null && currentPath !== historyRestoreOriginPath) {
      clearHistoryRestoreTimer();
      const rafId = window.requestAnimationFrame(resetHistoryRestore);
      return () => window.cancelAnimationFrame(rafId);
    }
  }, [pathname]);

  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}
