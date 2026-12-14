'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useQuiz } from '@/contexts/QuizContext';
import { useNotifications } from '@/contexts/NotificationContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import AchievementModal, { Achievements } from '@/lib/AchievementModal';
import RuleDivider from '@/components/ui/RuleDivider';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';

function hasDisplayableAchievements(achievements?: Achievements | null): boolean {
  if (!achievements) return false;
  return Boolean(
    (achievements.new_species && achievements.species_name) ||
      achievements.level_up ||
      (achievements.poster_updates && achievements.poster_updates.length > 0) ||
      (achievements.milestones && achievements.milestones.length > 0)
  );
}

export default function QuizResultPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();
  const { enqueueNotifications, markAsRead } = useNotifications();
  const { profileMethods } = useUserProfile();
  const [modalVisible, setModalVisible] = useState(false);
  const [hasShownModal, setHasShownModal] = useState(false);

  const hasValidXp =
    quizState.xp != null && typeof quizState.xp.total === 'number';
  const hasValidAchievements = hasDisplayableAchievements(quizState.achievements);
  const shouldShowModal = hasValidXp || hasValidAchievements;

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    if (!quizState.quiz) {
      router.replace('/quiz');
      return;
    }
  }, [authState.isLoading, authState.userToken, quizState.quiz, router]);

  useEffect(() => {
    if (!hasShownModal && shouldShowModal) {
      if (quizState.notifications?.length) {
        enqueueNotifications(quizState.notifications, { showToast: false });
      }
      setModalVisible(true);
      setHasShownModal(true);
    }
  }, [hasShownModal, shouldShowModal, quizState.notifications, enqueueNotifications]);

  if (authState.isLoading || !authState.userToken || !quizState.quiz) return null;

  const correctAnswersArray = quizState.correctAnswers || [];
  const totalQuestions =
    quizState.quiz?.multiple_choice_questions?.length || correctAnswersArray.length || 0;
  const correctCount = correctAnswersArray.filter((v) => v === true).length;
  const percentage = totalQuestions > 0 ? Math.round((correctCount / totalQuestions) * 100) : 0;

  const getMessage = () => {
    if (percentage === 100) return 'A spotless paper. Well done.';
    if (percentage >= 80) return 'Strong work — you know these species well.';
    if (percentage >= 60) return 'A solid effort. A little more reading will sharpen the details.';
    if (percentage >= 40) return 'Worth revisiting your field notes before the next sitting.';
    return 'Back to the field notes for another look.';
  };

  const handleModalClose = () => {
    setModalVisible(false);
    const notifIds = (quizState.notifications || []).map((n) => n.id);
    if (notifIds.length > 0) {
      markAsRead(notifIds);
    }
    profileMethods.fetchProfile();
  };

  const handleFinish = () => {
    quizMethods.clearQuiz();
    router.replace('/home');
  };

  return (
    <div className="page-background min-h-screen flex flex-col items-center justify-center px-5 py-10">
      <motion.div
        variants={folioContainer}
        initial="hidden"
        animate="visible"
        className="folio-double-frame rounded-sm max-w-sm w-full px-7 py-9 text-center"
      >
        <motion.p
          variants={folioItem}
          className="font-old-standard text-xs uppercase tracking-[0.24em] text-ink-muted mb-1"
        >
          University of Oxford
        </motion.p>
        <motion.h1
          variants={folioItem}
          className="text-2xl font-old-standard tracking-[0.12em] uppercase text-ink"
        >
          Examination results
        </motion.h1>

        <motion.div variants={folioItem}>
          <RuleDivider className="my-5" width="sm" />
        </motion.div>

        <motion.div
          initial={{ opacity: 0, scale: 0.88 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.48, delay: 0.12, ease: EASE_FOLIO }}
          className="my-6"
        >
          <div className="text-7xl font-old-standard text-oxblood leading-none tabular-nums mb-2">
            {percentage}%
          </div>
          <p className="text-lg font-garamond text-ink tabular-nums">
            {correctCount} out of {totalQuestions} correct
          </p>
          {hasValidXp && (
            <p className="text-base font-garamond font-semibold text-ochre mt-2 tabular-nums">
              +{quizState.xp!.total} XP earned
            </p>
          )}
        </motion.div>

        <motion.p
          variants={folioItem}
          className="text-base font-garamond italic text-ink-soft leading-relaxed mb-8"
        >
          {getMessage()}
        </motion.p>

        <motion.div variants={folioItem} className="flex flex-col gap-3">
          <button type="button" onClick={handleFinish} className="btn-primary text-lg py-3 w-full">
            Return home
          </button>
          <button
            type="button"
            onClick={() => {
              quizMethods.clearQuiz();
              router.replace('/quiz');
            }}
            className="btn-secondary text-lg py-3 w-full"
          >
            Try again
          </button>
        </motion.div>
      </motion.div>

      <AnimatePresence>
        {modalVisible && shouldShowModal && (
          <AchievementModal
            xp={hasValidXp ? quizState.xp! : undefined}
            achievements={hasValidAchievements ? quizState.achievements! : undefined}
            onClose={handleModalClose}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
