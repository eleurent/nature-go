'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { api, endpoints } from '@/lib/api';
import PosterIcon from '@/components/PosterIcon';
import NotificationBell from '@/components/NotificationBell';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { SettingsIcon } from '@/components/ui/ArchivalIcons';
import { getTitle } from '@/lib/titles';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';

interface Poster {
  id: string;
  name: string;
  icon: string;
  type: string;
  seen_count: number;
  total_count: number;
  level: string | null;
}

export default function ProfilePage() {
  const router = useRouter();
  const { authState, authMethods } = useAuth();
  const { profileState, profileMethods } = useUserProfile();
  const [posters, setPosters] = useState<Poster[]>([]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    profileMethods.fetchProfile();

    const fetchPosters = async () => {
      try {
        const response = await api.get(endpoints.poster.list);
        setPosters(response.data);
      } catch (error) {
        console.error('Failed to fetch posters:', error);
      }
    };
    fetchPosters();
  }, [authState.isLoading, authState.userToken]); // eslint-disable-line react-hooks/exhaustive-deps

  if (authState.isLoading || !authState.userToken) return null;

  const profile = profileState.profile;
  const levelSpan = profile ? profile.next_level_xp - profile.current_level_xp : 0;
  const xpProgress =
    profile && levelSpan > 0
      ? Math.min(100, Math.max(0, ((profile.xp - profile.current_level_xp) / levelSpan) * 100))
      : profile
      ? 100
      : 0;

  const birdPosters = posters.filter((p) => p.type === 'bird');
  const plantPosters = posters.filter((p) => p.type === 'plant');
  const insectPosters = posters.filter((p) => p.type === 'insect');

  const renderPoster = (poster: Poster) => (
    <motion.div key={poster.id} variants={folioItem}>
      <Link
        href={`/poster/detail?id=${poster.id}`}
        className="flex flex-col items-center"
        title={`${poster.name} (${poster.seen_count}/${poster.total_count})`}
      >
        <PosterIcon
          posterId={poster.id}
          posterName={poster.name}
          level={poster.level}
          seenCount={poster.seen_count}
          totalCount={poster.total_count}
          size={54}
        />
      </Link>
    </motion.div>
  );

  return (
    <div className="page-background min-h-screen pb-14">
      <TopBar
        onBack={() => router.back()}
        title="Profile"
        rightSlot={<NotificationBell subtle />}
      />

      <div className="max-w-lg mx-auto px-5 pt-5">
        {/* Naturalist dossier directly on rag paper — no boxy SaaS card */}
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: EASE_FOLIO }}
          className="flex gap-4 items-center"
        >
          <div className="w-[138px] flex-shrink-0 flex flex-col items-center">
            {profileState.avatar?.full ? (
              <Image
                src={profileState.avatar.full}
                alt="Naturalist portrait"
                width={145}
                height={268}
                className="h-[268px] w-auto object-contain drop-shadow-[0_6px_12px_rgba(36,25,17,0.18)]"
                priority
              />
            ) : (
              <div className="w-28 h-52 border border-dashed border-ink/20" />
            )}
            <Link
              href="/character"
              className="mt-2 text-xs font-garamond italic text-oxblood hover:underline underline-offset-2"
            >
              Change portrait
            </Link>
          </div>

          <div className="flex-1 min-w-0">
            <h1 className="text-[26px] font-old-standard text-ink leading-tight mb-1.5">
              {profile ? getTitle(profile.level) : 'Loading...'}
            </h1>

            {/* Classical level readout */}
            <div className="flex items-baseline gap-2 mb-3">
              <span className="text-[44px] font-old-standard text-oxblood leading-none tabular-nums">
                {profile?.level ?? 0}
              </span>
              <span className="text-[11px] font-old-standard uppercase tracking-[0.22em] text-ink-muted">
                Level
              </span>
            </div>

            {/* Clean classical oxblood ink XP bar */}
            <div className="mb-5">
              <div className="h-[7px] rounded-full bg-ink/[0.11] overflow-hidden">
                <motion.div
                  initial={{ width: 0 }}
                  animate={{ width: `${xpProgress}%` }}
                  transition={{ duration: 0.85, delay: 0.14, ease: EASE_FOLIO }}
                  className="h-full rounded-full bg-oxblood"
                />
              </div>
              <p className="text-xs font-garamond italic text-ink-muted mt-1.5 tabular-nums">
                {profile
                  ? levelSpan > 0
                    ? `${Math.max(0, profile.xp - profile.current_level_xp)} of ${levelSpan} XP to next rank`
                    : `${profile.xp.toLocaleString()} XP · Maximum rank`
                  : 'Loading XP...'}
              </p>
            </div>

            {/* Book-style dotted-leader stats */}
            <dl className="space-y-2 text-[15px] font-garamond">
              <div className="flex items-baseline">
                <dt className="text-ink-soft">Observations</dt>
                <span className="ledger-dots" aria-hidden="true" />
                <dd className="font-semibold text-ink tabular-nums">
                  {profile?.observations_count ?? 0}
                </dd>
              </div>
              <div className="flex items-baseline">
                <dt className="text-ink-soft">Species</dt>
                <span className="ledger-dots" aria-hidden="true" />
                <dd className="font-semibold text-ink tabular-nums">
                  {profile?.species_count ?? 0}
                </dd>
              </div>
              <div className="flex items-baseline">
                <dt className="text-ink-soft">Exams taken</dt>
                <span className="ledger-dots" aria-hidden="true" />
                <dd className="font-semibold text-ink tabular-nums">
                  {profile?.quiz_count ?? 0}
                </dd>
              </div>
              {profile?.quiz_mean_score != null && (
                <div className="flex items-baseline">
                  <dt className="text-ink-soft">Average score</dt>
                  <span className="ledger-dots" aria-hidden="true" />
                  <dd className="font-semibold text-ink tabular-nums">
                    {profile.quiz_mean_score.toFixed(1)} correct
                  </dd>
                </div>
              )}
            </dl>
          </div>
        </motion.section>

        <RuleDivider className="my-7" width="md" />

        {/* Field guides */}
        {posters.length > 0 && (
          <section className="mb-10">
            <h2 className="text-2xl font-old-standard text-center text-ink tracking-wide mb-5">
              Field guides
            </h2>

            {birdPosters.length > 0 && (
              <div className="mb-6">
                <h3 className="text-[11px] font-old-standard text-ink-muted uppercase tracking-[0.24em] mb-4 flex items-center gap-3">
                  <span className="flex-1 h-px bg-ink/15" />
                  <span>Birds</span>
                  <span className="flex-1 h-px bg-ink/15" />
                </h3>
                <motion.div
                  variants={folioContainer}
                  initial="hidden"
                  animate="visible"
                  className="grid grid-cols-4 sm:grid-cols-5 gap-x-1 gap-y-4 justify-items-center"
                >
                  {birdPosters.map(renderPoster)}
                </motion.div>
              </div>
            )}

            {plantPosters.length > 0 && (
              <div className={insectPosters.length > 0 ? 'mb-6' : ''}>
                <h3 className="text-[11px] font-old-standard text-ink-muted uppercase tracking-[0.24em] mb-4 flex items-center gap-3">
                  <span className="flex-1 h-px bg-ink/15" />
                  <span>Plants</span>
                  <span className="flex-1 h-px bg-ink/15" />
                </h3>
                <motion.div
                  variants={folioContainer}
                  initial="hidden"
                  animate="visible"
                  className="grid grid-cols-4 sm:grid-cols-5 gap-x-1 gap-y-4 justify-items-center"
                >
                  {plantPosters.map(renderPoster)}
                </motion.div>
              </div>
            )}

            {insectPosters.length > 0 && (
              <div>
                <h3 className="text-[11px] font-old-standard text-ink-muted uppercase tracking-[0.24em] mb-4 flex items-center gap-3">
                  <span className="flex-1 h-px bg-ink/15" />
                  <span>Insects</span>
                  <span className="flex-1 h-px bg-ink/15" />
                </h3>
                <motion.div
                  variants={folioContainer}
                  initial="hidden"
                  animate="visible"
                  className="grid grid-cols-4 sm:grid-cols-5 gap-x-1 gap-y-4 justify-items-center"
                >
                  {insectPosters.map(renderPoster)}
                </motion.div>
              </div>
            )}
          </section>
        )}

        {/* Footer actions */}
        <div className="pt-5 border-t border-ink/15 flex items-center justify-center gap-4">
          <button
            onClick={() => router.push('/settings')}
            className="btn-secondary text-base py-2 px-5"
          >
            <SettingsIcon size={16} />
            <span>Settings</span>
          </button>
          <button
            onClick={() => authMethods.signOut()}
            className="px-4 py-2 font-garamond text-base text-ink-soft hover:text-oxblood underline-offset-4 hover:underline transition-colors"
          >
            Sign out
          </button>
        </div>
      </div>
    </div>
  );
}
