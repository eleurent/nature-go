'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import Image from 'next/image';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { useSpecimenQueue } from '@/contexts/SpecimenQueueContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import NotificationBell from '@/components/NotificationBell';
import RuleDivider from '@/components/ui/RuleDivider';
import { EASE_FOLIO, SPRING_TACTILE, useSkipEntrance } from '@/lib/motion';
import { useT } from '@/lib/i18n';

let hasAnimatedHome = false;

interface CategoryButtonProps {
  href: string;
  imageSrc: string;
  label: string;
  disabled?: boolean;
  index: number;
  skipEntrance: boolean;
}

function CategoryButton({
  href,
  imageSrc,
  label,
  disabled,
  index,
  skipEntrance,
}: CategoryButtonProps) {
  const { t } = useT();
  const inner = (
    <motion.div
      initial={skipEntrance ? false : { opacity: 0, scale: 0.92 }}
      animate={{ opacity: disabled ? 0.34 : 1, scale: 1 }}
      transition={
        skipEntrance
          ? SPRING_TACTILE
          : { duration: 0.48, delay: 0.08 + index * 0.055, ease: EASE_FOLIO }
      }
      whileHover={disabled ? undefined : { y: -3, scale: 1.03 }}
      whileTap={disabled ? undefined : { scale: 0.94 }}
      className={`group flex flex-col items-center justify-center w-[90px] sm:w-28 text-center select-none ${
        disabled ? 'cursor-not-allowed' : 'cursor-pointer'
      }`}
    >
      <div className="relative w-[74px] h-[74px] sm:w-[86px] sm:h-[86px] flex items-center justify-center">
        {!disabled && (
          <div
            className="absolute inset-0 rounded-full border border-ink/0 group-hover:border-ink/20 group-hover:bg-ink/[0.03] transition-all duration-300"
            aria-hidden="true"
          />
        )}
        <Image
          src={imageSrc}
          alt={label}
          width={84}
          height={84}
          priority
          className="relative w-[70px] h-[70px] sm:w-[82px] sm:h-[82px] object-contain transition-transform duration-300 group-hover:scale-[1.05]"
        />
      </div>
      <span className="font-old-standard text-[11px] sm:text-[13px] tracking-[0.09em] sm:tracking-[0.14em] uppercase text-ink leading-tight mt-1.5 whitespace-nowrap group-hover:text-oxblood transition-colors">
        {label}
      </span>
      {disabled && (
        <span className="font-garamond italic text-[11px] text-ink-muted leading-none mt-0.5">
          {t('home.comingSoon')}
        </span>
      )}
    </motion.div>
  );

  if (disabled) return inner;
  return <Link href={href}>{inner}</Link>;
}

export default function HomePage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { profileState, profileMethods } = useUserProfile();
  const { pendingCount, readyCount } = useSpecimenQueue();
  const isOnline = useOnlineStatus();
  const { t } = useT();
  const skipEntrance = useSkipEntrance(hasAnimatedHome);
  const isAuthenticated = !authState.isLoading && Boolean(authState.userToken);

  useEffect(() => {
    if (isAuthenticated) {
      hasAnimatedHome = true;
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    profileMethods.fetchProfile();
  }, [authState.isLoading, authState.userToken]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (profileState.profile) {
      profileMethods.maybeSelectCharacter(router);
    }
  }, [profileState.profile]); // eslint-disable-line react-hooks/exhaustive-deps

  if (authState.isLoading || !authState.userToken) {
    return null;
  }

  const categories = [
    { href: '/species?type=bird', imageSrc: '/images/ornithology.png', label: t('discipline.bird') },
    { href: '/species?type=insect', imageSrc: '/images/entomology.png', label: t('discipline.insect') },
    { href: '/map', imageSrc: '/images/map.png', label: t('home.map') },
    { href: '/quiz', imageSrc: '/images/university.png', label: t('home.university') },
    { href: '/species?type=plant', imageSrc: '/images/botany.png', label: t('discipline.plant') },
  ];

  const naturalistYear = new Date().getFullYear() - 200;
  const hasQueuedSpecimens = pendingCount > 0 || readyCount > 0;
  const queueStatusParts: string[] = [];
  if (readyCount > 0) {
    queueStatusParts.push(
      readyCount === 1
        ? t('home.readyCountOne')
        : t('home.readyCountMany', { count: readyCount })
    );
  }
  if (pendingCount > 0) queueStatusParts.push(t('home.pendingCount', { count: pendingCount }));

  return (
    <div className="fixed inset-0 z-[1] overflow-y-auto overflow-x-hidden overscroll-none">
      <div
        className="min-h-full flex flex-col p-3 sm:p-4"
        style={{
          paddingTop: 'max(env(safe-area-inset-top, 12px), 12px)',
          paddingBottom: 'max(env(safe-area-inset-bottom, 12px), 12px)',
        }}
      >
        {/* Engraved 18th-century book page frame directly on rag paper */}
        <div className="folio-page-border flex-1 max-w-md w-full mx-auto flex flex-col justify-between gap-2 sm:gap-2.5 relative px-2.5 sm:px-4 pt-4 sm:pt-5 pb-3.5 sm:pb-4">
          {/* Corner registration ticks */}
          <span className="pointer-events-none absolute -top-[1px] -left-[1px] w-3 h-3 border-t border-l border-ink/45" aria-hidden="true" />
          <span className="pointer-events-none absolute -top-[1px] -right-[1px] w-3 h-3 border-t border-r border-ink/45" aria-hidden="true" />
          <span className="pointer-events-none absolute -bottom-[1px] -left-[1px] w-3 h-3 border-b border-l border-ink/45" aria-hidden="true" />
          <span className="pointer-events-none absolute -bottom-[1px] -right-[1px] w-3 h-3 border-b border-r border-ink/45" aria-hidden="true" />

          {/* Top right notification bell tucked inside frame */}
          <div className="absolute top-3 right-3 z-10">
            <NotificationBell />
          </div>

          {/* Masthead */}
          <motion.header
            initial={skipEntrance ? false : { opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, ease: EASE_FOLIO }}
            className="text-center pt-2 sm:pt-3 px-8"
          >
            <p className="font-garamond italic text-xs tracking-[0.18em] text-ink-muted mb-1">
              {t('home.eyebrow', { year: naturalistYear })}
            </p>
            <h1 className="text-[31px] font-old-standard tracking-[0.22em] text-ink leading-none">
              {t('home.contents')}
            </h1>
            <RuleDivider className="mt-2.5 sm:mt-3" width="sm" />

            {hasQueuedSpecimens && (
              <div className="mt-2.5 sm:mt-3 flex justify-center">
                <Link
                  href="/queue"
                  className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-vellum/80 border border-ink/25 hover:border-oxblood/50 hover:bg-vellum-tint text-xs font-garamond text-ink shadow-pill transition-colors"
                >
                  <span
                    className={`w-2 h-2 rounded-full flex-shrink-0 ${
                      isOnline ? 'bg-verdigris' : 'bg-ochre'
                    }`}
                    title={isOnline ? t('common.online') : t('common.offline')}
                    aria-hidden="true"
                  />
                  <span className="tracking-wide">
                    {t('home.pendingObservations')} · {queueStatusParts.join(' · ')}
                  </span>
                </Link>
              </div>
            )}
          </motion.header>

          {/* Centerpiece: 5 natural history disciplines */}
          <main className="flex-1 flex items-center justify-center py-1 shrink-0">
            <div className="relative w-full max-w-[330px] h-[324px] sm:max-w-[360px] sm:h-[358px] shrink-0 [--wheel-radius:clamp(110px,30.5vw,120px)] sm:[--wheel-radius:128px]">
              {categories.map((cat, index) => {
                const angle = (2 * Math.PI * index) / categories.length - Math.PI / 2;
                const cos = Math.cos(angle);
                const sin = Math.sin(angle);
                return (
                  <div
                    key={cat.label}
                    className="absolute"
                    style={{
                      left: `calc(50% + ${cos} * var(--wheel-radius))`,
                      top: `calc(50% + ${sin + 0.095} * var(--wheel-radius))`,
                      transform: 'translate(-50%, -50%)',
                    }}
                  >
                    <CategoryButton {...cat} index={index} skipEntrance={skipEntrance} />
                  </div>
                );
              })}
            </div>
          </main>

          {/* Bottom dock: hairline rule + symmetric 3-column bar */}
          <motion.footer
            initial={skipEntrance ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.44, delay: 0.16, ease: EASE_FOLIO }}
            className="pt-3 sm:pt-3.5 border-t border-ink/15 grid grid-cols-3 items-end"
          >
            {/* Naturalist profile */}
            <Link href="/profile" className="justify-self-start group flex flex-col items-center pl-1">
              <motion.div
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.94 }}
                transition={SPRING_TACTILE}
                className="relative"
              >
                {profileState.avatar?.bubble ? (
                  <Image
                    src={profileState.avatar.bubble}
                    alt={t('home.profile')}
                    width={64}
                    height={64}
                    priority
                    className="w-[62px] h-[62px] object-contain drop-shadow-[0_2px_5px_rgba(36,25,17,0.18)]"
                  />
                ) : (
                  <div className="w-[60px] h-[60px] rounded-full bg-vellum-deep border border-ink/25" />
                )}
                {profileState.profile && (
                  <span className="absolute -bottom-0.5 -right-1 px-1.5 py-[1px] rounded-[2px] bg-[#efe0bc] border border-ink/35 text-[10px] font-old-standard text-ink tabular-nums">
                    {t('home.levelShort', { level: profileState.profile.level })}
                  </span>
                )}
              </motion.div>
              <span className="font-garamond text-xs text-ink-soft mt-1.5 group-hover:text-oxblood transition-colors">
                {t('home.profile')}
              </span>
            </Link>

            {/* Primary observe binoculars button — etched ink ring directly on paper */}
            <Link href="/camera" className="justify-self-center group flex flex-col items-center">
              <motion.div
                whileHover={{ scale: 1.05, y: -1 }}
                whileTap={{ scale: 0.93 }}
                transition={SPRING_TACTILE}
                className="relative w-[70px] h-[70px] rounded-full border border-ink/55 flex items-center justify-center bg-ink/[0.02] group-hover:border-oxblood/70 group-hover:bg-oxblood/[0.04] transition-colors"
                style={{
                  boxShadow: 'inset 0 0 0 3px rgba(242, 226, 189, 0.55), inset 0 0 0 4px rgba(36, 25, 17, 0.16)',
                }}
              >
                <Image
                  src="/images/binoculars.png"
                  alt={t('home.observeAlt')}
                  width={48}
                  height={48}
                  priority
                  className="object-contain"
                />
              </motion.div>
              <span className="font-old-standard text-[11px] tracking-[0.18em] uppercase text-ink mt-1.5 group-hover:text-oxblood transition-colors">
                {t('home.observe')}
              </span>
            </Link>

            {/* Symmetric settings shortcut */}
            <Link href="/settings" className="justify-self-end group flex flex-col items-center pr-2 pb-0.5">
              <motion.div
                whileHover={{ rotate: 24, scale: 1.06 }}
                whileTap={{ scale: 0.92 }}
                transition={SPRING_TACTILE}
                className="w-11 h-11 rounded-full border border-ink/25 flex items-center justify-center group-hover:border-oxblood/45 group-hover:bg-ink/[0.03] transition-colors mb-1.5"
              >
                <Image
                  src="/images/settings.png"
                  alt=""
                  width={24}
                  height={24}
                  priority
                  className="object-contain opacity-90"
                />
              </motion.div>
              <span className="font-garamond text-xs text-ink-soft group-hover:text-oxblood transition-colors">
                {t('home.settings')}
              </span>
            </Link>
          </motion.footer>
        </div>
      </div>
    </div>
  );
}
