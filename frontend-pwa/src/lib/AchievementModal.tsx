'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import PosterIcon from '@/components/PosterIcon';
import RarityBadge from '@/components/ui/RarityBadge';
import RuleDivider from '@/components/ui/RuleDivider';
import { CompassIcon, MagnifierIcon } from '@/components/ui/ArchivalIcons';
import { resolveMediaUrl } from '@/lib/media';
import { getTitle } from '@/lib/titles';
import { getPosterLevelLabel, Language, translate, useT } from '@/lib/i18n';
import { EASE_FOLIO, modalBackdrop, modalCard } from '@/lib/motion';

interface ObservationXpBreakdownItem {
  value: number;
  reason: Record<string, string>;
}

interface QuizXpBreakdownItem {
  total: number;
  breakdown: ObservationXpBreakdownItem[];
}

export interface Achievements {
  new_species?: boolean;
  species_name?: string;
  species_illustration_url?: string | null;
  species_rarity?: string;
  species_rarity_reason?: string;
  species_is_vagrant?: boolean;
  level_up?: { old_level: number; new_level: number };
  poster_updates?: {
    poster_name: string;
    poster_id: string;
    old_level: string | null;
    new_level: string | null;
    seen_count?: number;
    total_count?: number;
  }[];
  milestones?: {
    title: string;
    message: string;
    milestone_key?: string;
  }[];
}

interface AchievementModalProps {
  xp?: {
    total: number;
    breakdown: (ObservationXpBreakdownItem | QuizXpBreakdownItem)[];
  };
  achievements?: Achievements;
  onClose: () => void;
}

type Slide =
  | { type: 'xp' }
  | {
      type: 'new_species';
      name: string;
      illustrationUrl: string | null;
      rarity: string;
      rarityReason?: string;
      isVagrant?: boolean;
    }
  | { type: 'level_up'; old_level: number; new_level: number }
  | {
      type: 'poster';
      poster_id: string;
      poster_name: string;
      old_level: string | null;
      new_level: string | null;
      seen_count?: number;
      total_count?: number;
    }
  | { type: 'milestone'; title: string; message: string };

function parseReason(reason: Record<string, string>, language: Language): string {
  if ('Rarity' in reason) {
    if (reason.Rarity === 'Common' || reason.Rarity === 'Very Common') {
      return translate(language, 'achievements.reasonCommon');
    }
    if (reason.Rarity === 'Uncommon') return translate(language, 'achievements.reasonUncommon');
    if (reason.Rarity === 'Rare') return translate(language, 'achievements.reasonRare');
    if (reason.Rarity === 'Legendary') return translate(language, 'achievements.reasonLegendary');
  } else if ('Familiarity' in reason) {
    if (reason.Familiarity === 'New') return translate(language, 'achievements.reasonNew');
    if (reason.Familiarity === 'Unfamiliar') {
      return translate(language, 'achievements.reasonUnfamiliar');
    }
    if (reason.Familiarity === 'Familiar') return translate(language, 'achievements.reasonFamiliar');
    if (reason.Familiarity === 'Expert') return translate(language, 'achievements.reasonExpert');
  }
  return JSON.stringify(reason);
}

function normalizeXpBreakdown(
  breakdown: (ObservationXpBreakdownItem | QuizXpBreakdownItem)[] | undefined,
  language: Language
): { label: string; value: number }[] {
  if (!breakdown) return [];
  return breakdown.map((item, idx) => {
    if ('reason' in item && item.reason) {
      return {
        label: parseReason(item.reason, language),
        value: item.value,
      };
    }
    const quizItem = item as QuizXpBreakdownItem;
    return {
      label: translate(language, 'achievements.questionRow', { index: idx + 1 }),
      value: quizItem.total ?? 0,
    };
  });
}

const POSTER_LEVEL_BADGE: Record<string, string> = {
  Bronze: 'bg-[#f4e5d4] text-[#6e3819] border-[#8c4b26]/40',
  Silver: 'bg-[#f0f1ef] text-[#3d4650] border-[#59636e]/40',
  Gold: 'bg-[#fbf2da] text-[#7a5010] border-[#9e701e]/45',
};

type RevealPhase = 0 | 1 | 2 | 3;

const ARCHIVAL_CONFETTI_COLORS = ['#9b6a20', '#7a1f1f', '#2d5c42', '#244b6e', '#c79740', '#6e3819'];

function SpeciesRevealSlide({
  name,
  illustrationUrl,
  rarity,
  rarityReason,
  isVagrant,
  skipped,
  reducedMotion,
  onSkip,
  onRevealComplete,
}: {
  name: string;
  illustrationUrl: string | null;
  rarity: string;
  rarityReason?: string;
  isVagrant?: boolean;
  skipped: boolean;
  reducedMotion: boolean;
  onSkip: () => void;
  onRevealComplete: () => void;
}) {
  const { t } = useT();
  const [phase, setPhase] = useState<RevealPhase>(reducedMotion || skipped ? 3 : 0);

  useEffect(() => {
    if (reducedMotion || skipped) {
      setPhase(3);
      onRevealComplete();
      return;
    }
    setPhase(0);
    const t1 = setTimeout(() => setPhase(1), 1200);
    const t2 = setTimeout(() => setPhase(2), 2400);
    const t3 = setTimeout(() => {
      setPhase(3);
      onRevealComplete();
    }, 2750);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
    };
  }, [reducedMotion, skipped, onRevealComplete]);

  const resolvedIllustrationUrl = resolveMediaUrl(illustrationUrl);
  const hasIllustration = Boolean(resolvedIllustrationUrl);

  return (
    <div
      className={`text-center py-2 relative overflow-hidden ${phase < 3 ? 'cursor-pointer' : ''}`}
      onClick={phase < 3 ? onSkip : undefined}
    >
      <AnimatePresence>
        {phase === 2 && !reducedMotion && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 0.92 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.35 }}
            className="absolute inset-0 z-10 bg-vellum-tint rounded-xl"
          />
        )}
      </AnimatePresence>

      <div className="relative w-44 h-44 mx-auto mb-5 flex items-center justify-center">
        <div
          className="absolute inset-2 rounded-full border border-ink/10 bg-vellum-deep/40"
          aria-hidden="true"
        />

        {hasIllustration ? (
          <>
            {phase < 3 && (
              <motion.img
                src={resolvedIllustrationUrl!}
                alt={t('achievements.unidentifiedAlt')}
                animate={
                  phase === 0
                    ? { rotate: [-1.5, 1.5, -1.5] }
                    : phase === 1
                      ? { x: [-3, 3, -4, 4, -2, 2, 0], rotate: [-2.5, 2.5, -3, 3, 0] }
                      : { opacity: 0 }
                }
                transition={{
                  repeat: phase < 2 ? Infinity : 0,
                  duration: phase === 0 ? 1.1 : 0.45,
                  ease: 'easeInOut',
                }}
                className="relative w-36 h-36 object-contain"
                style={{ filter: 'brightness(0) sepia(0.25) opacity(0.82)' }}
              />
            )}
            {phase === 3 && (
              <motion.img
                src={resolvedIllustrationUrl!}
                alt={name}
                initial={reducedMotion ? false : { scale: 0.72, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: reducedMotion ? 0 : 0.5, ease: EASE_FOLIO }}
                className="relative w-40 h-40 object-contain drop-shadow-[0_6px_14px_rgba(36,25,17,0.18)]"
              />
            )}
          </>
        ) : (
          <motion.div
            animate={phase < 3 && !reducedMotion ? { scale: [0.96, 1.04, 0.96] } : { scale: 1 }}
            transition={{ repeat: phase < 3 ? Infinity : 0, duration: 1.2 }}
            className="relative w-24 h-24 rounded-full border border-ink/20 bg-vellum flex items-center justify-center text-ink-soft"
          >
            {phase < 3 ? (
              <span className="font-old-standard text-4xl text-ink-muted">?</span>
            ) : (
              <MagnifierIcon size={36} className="text-verdigris" />
            )}
          </motion.div>
        )}

        {phase === 3 && !reducedMotion && (
          <div className="absolute inset-0 pointer-events-none overflow-visible">
            {Array.from({ length: 18 }).map((_, i) => {
              const angle = (i / 18) * Math.PI * 2;
              const dist = 68 + (i % 3) * 18;
              return (
                <motion.span
                  key={i}
                  initial={{ opacity: 0.95, x: 0, y: 0, scale: 1, rotate: 0 }}
                  animate={{
                    opacity: 0,
                    x: Math.cos(angle) * dist,
                    y: Math.sin(angle) * dist,
                    scale: 0.35,
                    rotate: (i % 2 === 0 ? 1 : -1) * 180,
                  }}
                  transition={{ duration: 0.85, ease: EASE_FOLIO, delay: (i % 4) * 0.03 }}
                  className="absolute top-1/2 left-1/2 rounded-full"
                  style={{
                    width: i % 3 === 0 ? 7 : 5,
                    height: i % 3 === 0 ? 7 : 5,
                    backgroundColor: ARCHIVAL_CONFETTI_COLORS[i % ARCHIVAL_CONFETTI_COLORS.length],
                  }}
                />
              );
            })}
          </div>
        )}
      </div>

      <p className="font-old-standard text-xs uppercase tracking-[0.22em] text-ink-muted mb-1.5">
        {phase < 3 ? t('achievements.newSpecies') : t('achievements.newDiscovery')}
      </p>

      <h3
        className={`text-2xl font-special-elite leading-snug mb-2 transition-colors duration-300 ${
          phase < 3 ? 'text-ink-faint tracking-widest' : 'text-ink'
        }`}
      >
        {phase < 3 ? '· · ·' : name}
      </h3>

      {phase < 3 && (
        <p className="text-xs font-garamond italic text-ink-muted">
          {t('achievements.tapToReveal')}
        </p>
      )}

      {phase === 3 && (
        <motion.div
          initial={reducedMotion ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: reducedMotion ? 0 : 0.35, ease: EASE_FOLIO }}
          className="space-y-2"
        >
          <div className="flex items-center justify-center gap-2 flex-wrap">
            <RarityBadge rarity={rarity} />
            {isVagrant && (
              <span
                title={t('rarity.vagrantTitle')}
                className="inline-flex items-center rounded-[3px] border border-dashed border-oxblood/50 bg-oxblood-soft/85 px-2.5 py-0.5 font-old-standard text-[11px] uppercase tracking-[0.16em] text-oxblood"
              >
                {t('rarity.vagrant')}
              </span>
            )}
          </div>
          {rarityReason && (
            <p className="text-sm font-garamond italic text-ink-soft leading-snug px-2">
              {rarityReason}
            </p>
          )}
          <p className="text-xs font-garamond italic text-ink-muted">
            {t('achievements.addedToCollection')}
          </p>
        </motion.div>
      )}
    </div>
  );
}

export default function AchievementModal({ xp, achievements, onClose }: AchievementModalProps) {
  const { t, language } = useT();
  const prefersReducedMotion = Boolean(useReducedMotion());
  const [currentSlide, setCurrentSlide] = useState(0);
  const [xpCountUp, setXpCountUp] = useState(0);
  const [revealComplete, setRevealComplete] = useState(prefersReducedMotion);
  const [revealSkipped, setRevealSkipped] = useState(false);

  const slides: Slide[] = [];
  if (achievements?.new_species && achievements.species_name) {
    slides.push({
      type: 'new_species',
      name: achievements.species_name,
      illustrationUrl: achievements.species_illustration_url || null,
      rarity: achievements.species_rarity || 'Common',
      rarityReason: achievements.species_rarity_reason,
      isVagrant: Boolean(achievements.species_is_vagrant),
    });
  }
  if (xp) {
    slides.push({ type: 'xp' });
  }
  if (achievements?.level_up) {
    slides.push({
      type: 'level_up',
      old_level: achievements.level_up.old_level,
      new_level: achievements.level_up.new_level,
    });
  }
  if (achievements?.poster_updates) {
    for (const poster of achievements.poster_updates) {
      slides.push({
        type: 'poster',
        poster_id: poster.poster_id,
        poster_name: poster.poster_name,
        old_level: poster.old_level,
        new_level: poster.new_level,
        seen_count: poster.seen_count,
        total_count: poster.total_count,
      });
    }
  }
  if (achievements?.milestones) {
    for (const milestone of achievements.milestones) {
      slides.push({
        type: 'milestone',
        title: milestone.title,
        message: milestone.message,
      });
    }
  }

  const isLastSlide = currentSlide >= slides.length - 1;
  const slide = slides[currentSlide];
  const xpRows = normalizeXpBreakdown(xp?.breakdown, language);

  const handleRevealComplete = useCallback(() => {
    setRevealComplete(true);
  }, []);

  const skipReveal = useCallback(() => {
    setRevealSkipped(true);
    setRevealComplete(true);
  }, []);

  useEffect(() => {
    if (slide?.type === 'new_species' && !prefersReducedMotion) {
      setRevealComplete(false);
      setRevealSkipped(false);
    } else {
      setRevealComplete(true);
    }
  }, [currentSlide, slide?.type, prefersReducedMotion]);

  useEffect(() => {
    if (slide?.type !== 'xp' || !xp) return;
    const target = xp.total;
    if (target <= 0 || prefersReducedMotion) {
      setXpCountUp(Math.max(0, target));
      return;
    }
    const duration = 680;
    const steps = 20;
    const increment = target / steps;
    let current = 0;
    const interval = setInterval(() => {
      current += increment;
      if (current >= target) {
        setXpCountUp(target);
        clearInterval(interval);
      } else {
        setXpCountUp(Math.round(current));
      }
    }, duration / steps);
    return () => clearInterval(interval);
  }, [currentSlide, slide?.type, xp, prefersReducedMotion]);

  // Close dialog on Escape
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const advance = useCallback(() => {
    if (!revealComplete) {
      skipReveal();
      return;
    }
    if (isLastSlide) {
      onClose();
      return;
    }
    setCurrentSlide((prev) => prev + 1);
  }, [isLastSlide, onClose, revealComplete, skipReveal]);

  if (!slide) return null;

  return (
    <motion.div
      role="dialog"
      aria-modal="true"
      aria-label={t('achievements.dialogAria')}
      variants={modalBackdrop}
      initial="hidden"
      animate="visible"
      exit="exit"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/70 backdrop-blur-[3px] px-5"
      onClick={advance}
    >
      <motion.div
        variants={modalCard}
        initial="hidden"
        animate="visible"
        exit="exit"
        className="relative w-full max-w-sm"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="folio-card-solid rounded-xl overflow-hidden">
          <div className="h-1 bg-gradient-to-r from-oxblood via-ochre to-oxblood" />

          <div className="px-7 pt-6 pb-3 min-h-[250px] flex flex-col justify-center">
            <AnimatePresence mode="wait">
              <motion.div
                key={currentSlide}
                initial={prefersReducedMotion ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReducedMotion ? undefined : { opacity: 0, y: -10 }}
                transition={{ duration: prefersReducedMotion ? 0 : 0.25, ease: EASE_FOLIO }}
              >
                {slide.type === 'xp' && (
                  <div>
                    <p className="text-center font-old-standard text-xs uppercase tracking-[0.22em] text-ink-muted mb-5">
                      {t('achievements.xpGained')}
                    </p>
                    <div className="space-y-2.5">
                      {xpRows.map((item, index) => (
                        <div key={index} className="flex justify-between items-baseline text-base">
                          <span className="font-garamond text-ink-soft">{item.label}</span>
                          <span className="font-garamond font-semibold text-oxblood tabular-nums">
                            +{item.value} XP
                          </span>
                        </div>
                      ))}
                    </div>
                    <RuleDivider className="my-5" ornament="none" width="full" />
                    <div className="flex justify-between items-baseline">
                      <span className="font-old-standard text-lg tracking-wider uppercase text-ink">
                        {t('achievements.total')}
                      </span>
                      <span className="text-3xl font-old-standard font-bold text-oxblood tabular-nums">
                        +{xpCountUp} XP
                      </span>
                    </div>
                  </div>
                )}

                {slide.type === 'new_species' && (
                  <SpeciesRevealSlide
                    name={slide.name}
                    illustrationUrl={slide.illustrationUrl}
                    rarity={slide.rarity}
                    rarityReason={slide.rarityReason}
                    isVagrant={slide.isVagrant}
                    skipped={revealSkipped}
                    reducedMotion={prefersReducedMotion}
                    onSkip={skipReveal}
                    onRevealComplete={handleRevealComplete}
                  />
                )}

                {slide.type === 'level_up' && (
                  <div className="text-center py-2">
                    <p className="font-old-standard text-[11px] uppercase tracking-[0.24em] text-ink-muted mb-2">
                      {t('achievements.royalSociety')}
                    </p>
                    <h3 className="font-old-standard text-2xl text-ink mb-4">
                      {t('achievements.rankPromotion')}
                    </h3>

                    <div className="border-y border-ink/15 py-3 mb-4">
                      <p className="text-xs font-garamond italic text-ink-muted mb-0.5">
                        {t('achievements.formerly')}
                      </p>
                      <p className="text-base font-garamond text-ink-soft">
                        {getTitle(slide.old_level, language)}
                      </p>
                    </div>

                    <p className="text-xs font-garamond italic text-ink-muted mb-1">
                      {t('achievements.elevatedTo')}
                    </p>
                    <p className="text-2xl font-old-standard font-bold text-oxblood mb-1">
                      {getTitle(slide.new_level, language)}
                    </p>
                    <p className="text-sm font-garamond text-ochre font-medium tabular-nums">
                      {t('achievements.levelNumber', { level: slide.new_level })}
                    </p>
                  </div>
                )}

                {slide.type === 'poster' && (
                  <div className="text-center py-2">
                    <div className="flex justify-center mb-4">
                      <PosterIcon
                        posterId={slide.poster_id}
                        posterName={slide.poster_name}
                        level={slide.new_level}
                        seenCount={slide.seen_count ?? 1}
                        totalCount={slide.total_count ?? 1}
                        size={86}
                        showLabel={false}
                      />
                    </div>
                    <p className="font-old-standard text-xs uppercase tracking-[0.22em] text-ink-muted mb-1.5">
                      {slide.old_level
                        ? t('achievements.guideUpgraded')
                        : t('achievements.guideUnlocked')}
                    </p>
                    <p className="text-xl font-old-standard text-ink mb-3">
                      {slide.poster_name}
                    </p>
                    <div className="flex items-center justify-center gap-2">
                      {slide.old_level && (
                        <>
                          <span className="text-sm font-garamond text-ink-muted">
                            {getPosterLevelLabel(slide.old_level, language)}
                          </span>
                          <span className="text-ink-faint">→</span>
                        </>
                      )}
                      <span
                        className={`inline-block px-3.5 py-1 rounded-full border text-sm font-garamond font-semibold ${
                          POSTER_LEVEL_BADGE[slide.new_level || ''] ||
                          'bg-vellum-deep text-ink border-ink/20'
                        }`}
                      >
                        {t('achievements.rankBadge', {
                          level: getPosterLevelLabel(slide.new_level, language),
                        })}
                      </span>
                    </div>
                  </div>
                )}

                {slide.type === 'milestone' && (
                  <div className="text-center py-2">
                    <div className="w-14 h-14 mx-auto mb-4 rounded-full bg-vellum-deep/75 border border-ink/15 flex items-center justify-center">
                      <CompassIcon size={26} className="text-oxblood" />
                    </div>
                    <h3 className="font-old-standard text-xl text-ink mb-2">
                      {slide.title}
                    </h3>
                    <p className="font-garamond text-base text-ink-soft leading-relaxed">
                      {slide.message}
                    </p>
                  </div>
                )}
              </motion.div>
            </AnimatePresence>
          </div>

          <div className="px-7 pb-6 pt-3">
            <button
              type="button"
              onClick={advance}
              className="w-full btn-primary text-lg py-2.5"
            >
              {!revealComplete
                ? t('achievements.reveal')
                : isLastSlide
                  ? t('common.done')
                  : t('common.continue')}
            </button>

            {slides.length > 1 && (
              <div className="flex justify-center gap-1.5 mt-3.5" aria-hidden="true">
                {slides.map((_, i) => (
                  <div
                    key={i}
                    className={`h-1.5 rounded-full transition-all duration-300 ${
                      i === currentSlide
                        ? 'bg-oxblood w-5'
                        : i < currentSlide
                          ? 'bg-ochre/70 w-1.5'
                          : 'bg-ink/20 w-1.5'
                    }`}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
