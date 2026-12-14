'use client';

import React, { ReactNode, useEffect, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';
import {
  MotionConfig,
  PresenceContext,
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

const POPSTATE_PRESENCE: React.ContextType<typeof PresenceContext> = {
  id: 'popstate-nav',
  isPresent: true,
  initial: false,
  register: () => () => {},
};

const normalizePathname = (value: string | null | undefined): string => {
  if (!value) return '/';
  const trimmed = value.replace(/\/+$/, '');
  return trimmed || '/';
};

export function MotionProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [suppressInitial, setSuppressInitial] = useState(false);
  const [popstateSeq, setPopstateSeq] = useState(0);
  const pathnameRef = useRef(pathname);
  pathnameRef.current = pathname;
  const popstateOriginPathRef = useRef<string | null>(null);

  useEffect(() => {
    const handlePopState = () => {
      popstateOriginPathRef.current = normalizePathname(pathnameRef.current);
      setSuppressInitial(true);
      setPopstateSeq((seq) => seq + 1);
    };

    window.addEventListener('popstate', handlePopState, true);
    return () => {
      window.removeEventListener('popstate', handlePopState, true);
    };
  }, []);

  useEffect(() => {
    if (!suppressInitial) return;

    const currentPath = normalizePathname(pathname);
    const originPath = popstateOriginPathRef.current;
    const targetPath =
      typeof window !== 'undefined' ? normalizePathname(window.location.pathname) : currentPath;

    let rafId: number | null = null;
    let timerId: ReturnType<typeof setTimeout> | null = null;

    const reset = () => {
      popstateOriginPathRef.current = null;
      setSuppressInitial(false);
    };

    if (originPath !== null && currentPath !== originPath) {
      // Restored route committed; re-enable entrance animations on the next frame.
      rafId = window.requestAnimationFrame(reset);
    } else if (targetPath === currentPath) {
      // Same-pathname popstate (e.g. query/hash change): briefly suppress remount animations.
      timerId = setTimeout(() => {
        rafId = window.requestAnimationFrame(reset);
      }, 120);
    } else {
      // Route transition still in flight; fallback ensures suppression never sticks.
      timerId = setTimeout(reset, 350);
    }

    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      if (timerId !== null) clearTimeout(timerId);
    };
  }, [suppressInitial, pathname, popstateSeq]);

  return (
    <MotionConfig reducedMotion="user">
      <PresenceContext.Provider value={suppressInitial ? POPSTATE_PRESENCE : null}>
        {children}
      </PresenceContext.Provider>
    </MotionConfig>
  );
}
