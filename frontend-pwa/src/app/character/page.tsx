'use client';

import { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import Image from 'next/image';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import { AVATAR_PATHS, AVATAR_NAMES } from '@/lib/avatars';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { CheckIcon } from '@/components/ui/ArchivalIcons';
import { folioContainer, folioItem, SPRING_TACTILE, useSkipEntrance } from '@/lib/motion';
import { useT } from '@/lib/i18n';

export default function CharacterSelectionPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { profileState, profileMethods } = useUserProfile();
  const { t } = useT();
  const skipEntrance = useSkipEntrance();
  const [selectedAvatar, setSelectedAvatar] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hadExistingAvatarRef = useRef<boolean | null>(null);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    if (!profileState.profile) {
      profileMethods.fetchProfile();
    }
  }, [authState.isLoading, authState.userToken, profileState.profile, profileMethods, router]);

  useEffect(() => {
    if (profileState.profile && hadExistingAvatarRef.current === null) {
      hadExistingAvatarRef.current = Boolean(profileState.profile.avatar);
    }
    if (!selectedAvatar && profileState.profile?.avatar) {
      setSelectedAvatar(profileState.profile.avatar);
    }
  }, [profileState.profile, selectedAvatar]);

  const handleSelectAvatar = async () => {
    if (!selectedAvatar) return;

    setIsLoading(true);
    setError(null);
    try {
      await profileMethods.updateAvatarAsync(selectedAvatar);
      if (hadExistingAvatarRef.current) {
        router.back();
      } else {
        router.replace('/home');
      }
    } catch (err) {
      console.error('Failed to update avatar:', err);
      setError(t('character.saveError'));
    } finally {
      setIsLoading(false);
    }
  };

  if (authState.isLoading || !authState.userToken) {
    return null;
  }

  return (
    <div className="page-background min-h-screen flex flex-col">
      <TopBar onBack={() => router.back()} />

      <div className="flex-1 max-w-md w-full mx-auto px-5 pt-4 pb-32">
        <motion.div
          initial={skipEntrance ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center mb-6"
        >
          <h1 className="text-[28px] font-old-standard tracking-wide text-ink">
            {t('character.title')}
          </h1>
          <RuleDivider className="my-3" width="sm" />
          <p className="font-garamond italic text-base text-ink-soft">
            {t('character.subtitle')}
          </p>
        </motion.div>

        <motion.div
          variants={folioContainer}
          initial={skipEntrance ? false : 'hidden'}
          animate="visible"
          className="grid grid-cols-3 gap-3"
        >
          {AVATAR_NAMES.map((name) => {
            const isSelected = selectedAvatar === name;
            return (
              <motion.button
                key={name}
                type="button"
                variants={folioItem}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.96 }}
                transition={SPRING_TACTILE}
                onClick={() => {
                  setError(null);
                  setSelectedAvatar(name);
                }}
                aria-label={t('character.selectAria', { name: name.replace('_', ' ') })}
                aria-pressed={isSelected}
                className={`relative aspect-[3/4] rounded-[3px] p-2 flex items-end justify-center overflow-hidden transition-all duration-200 ${
                  isSelected
                    ? 'bg-vellum-tint/85 ring-2 ring-oxblood border border-oxblood/50 shadow-folio'
                    : 'bg-vellum/35 border border-ink/18 hover:border-ink/40 hover:bg-vellum/60'
                }`}
              >
                <div className="relative w-full h-full">
                  <Image
                    src={AVATAR_PATHS[name].full}
                    alt={name.replace('_', ' ')}
                    fill
                    className="object-contain object-bottom drop-shadow-[0_3px_6px_rgba(36,25,17,0.14)]"
                  />
                </div>
                {isSelected && (
                  <motion.div
                    initial={{ scale: 0 }}
                    animate={{ scale: 1 }}
                    transition={SPRING_TACTILE}
                    className="absolute top-1.5 right-1.5 w-5 h-5 bg-oxblood text-vellum-tint rounded-full flex items-center justify-center shadow-sm"
                  >
                    <CheckIcon size={12} />
                  </motion.div>
                )}
              </motion.button>
            );
          })}
        </motion.div>
      </div>

      {/* Sticky bottom action bar */}
      <div
        className="fixed bottom-0 left-0 right-0 z-20 px-5 pt-5 pb-6 bg-gradient-to-t from-vellum-warm via-vellum-warm/95 to-transparent"
        style={{ paddingBottom: 'max(env(safe-area-inset-bottom, 20px), 20px)' }}
      >
        <div className="max-w-md mx-auto space-y-2.5">
          {error && (
            <p role="alert" className="text-center font-garamond italic text-sm text-madder">
              {error}
            </p>
          )}
          <button
            type="button"
            onClick={handleSelectAvatar}
            disabled={!selectedAvatar || isLoading}
            className="btn-primary text-lg py-3 w-full"
          >
            {isLoading
              ? t('common.saving')
              : hadExistingAvatarRef.current
                ? t('character.savePortrait')
                : t('common.continue')}
          </button>
        </div>
      </div>
    </div>
  );
}
