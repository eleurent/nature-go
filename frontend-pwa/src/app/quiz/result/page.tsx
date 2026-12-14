'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useQuiz, QuestionType } from '@/contexts/QuizContext';
import { useNotifications } from '@/contexts/NotificationContext';
import { useUserProfile } from '@/contexts/UserProfileContext';
import AchievementModal, { Achievements } from '@/lib/AchievementModal';
import RuleDivider from '@/components/ui/RuleDivider';
import {
  CheckIcon,
  ChevronRightIcon,
  CloseIcon,
  FeatherIcon,
  MagnifierIcon,
  ScrollIcon,
} from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';
import { useT } from '@/lib/i18n';

function hasDisplayableAchievements(achievements?: Achievements | null): boolean {
  if (!achievements) return false;
  return Boolean(
    (achievements.new_species && achievements.species_name) ||
      achievements.level_up ||
      (achievements.poster_updates && achievements.poster_updates.length > 0) ||
      (achievements.milestones && achievements.milestones.length > 0)
  );
}

function QuestionTypeBadgeIcon({ type }: { type?: QuestionType }) {
  const { t } = useT();
  switch (type) {
    case 'visual_plate':
      return (
        <span
          title={t('quizQuestion.illustration')}
          aria-label={t('quizQuestion.illustration')}
          className="text-oxblood/80 flex-shrink-0"
        >
          <FeatherIcon size={13} />
        </span>
      );
    case 'visual_photo':
      return (
        <span
          title={t('quizQuestion.photo')}
          aria-label={t('quizQuestion.photo')}
          className="text-prussian/85 flex-shrink-0"
        >
          <MagnifierIcon size={13} />
        </span>
      );
    default:
      return (
        <span
          title={t('quizQuestion.notes')}
          aria-label={t('quizQuestion.notes')}
          className="text-ink-muted flex-shrink-0"
        >
          <ScrollIcon size={13} />
        </span>
      );
  }
}

export default function QuizResultPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();
  const { enqueueNotifications, markAsRead } = useNotifications();
  const { profileMethods } = useUserProfile();
  const { t } = useT();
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
    // Refresh university ledger stats so the spaced-repetition due count is up to date
    quizMethods.fetchStats();
  }, [authState.isLoading, authState.userToken, quizState.quiz, router, quizMethods]);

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

  const questions = quizState.quiz.multiple_choice_questions || [];
  const correctAnswersArray = quizState.correctAnswers || [];
  const totalQuestions = questions.length || correctAnswersArray.length || 0;
  const correctCount = correctAnswersArray.filter((v) => v === true).length;
  const missedCount = correctAnswersArray.filter((v) => v === false).length;
  const percentage = totalQuestions > 0 ? Math.round((correctCount / totalQuestions) * 100) : 0;

  const getMessage = () => {
    if (percentage === 100) return t('quizResult.msg100');
    if (percentage >= 80) return t('quizResult.msg80');
    if (percentage >= 60) return t('quizResult.msg60');
    if (percentage >= 40) return t('quizResult.msg40');
    return t('quizResult.msgLow');
  };

  const handleModalClose = () => {
    setModalVisible(false);
    const notifIds = (quizState.notifications || []).map((n) => n.id);
    if (notifIds.length > 0) {
      markAsRead(notifIds);
    }
    profileMethods.fetchProfile();
  };

  const handleSitAnotherPaper = () => {
    quizMethods.clearQuiz();
    router.replace('/quiz');
  };

  const handleFinish = () => {
    quizMethods.clearQuiz();
    router.replace('/home');
  };

  const stats = quizState.stats;

  return (
    <div className="page-background min-h-screen flex flex-col items-center justify-center px-5 py-10">
      <motion.div
        variants={folioContainer}
        initial="hidden"
        animate="visible"
        className="folio-double-frame rounded-sm max-w-md w-full px-6 py-8 sm:px-7 text-center"
      >
        <motion.p
          variants={folioItem}
          className="font-old-standard text-xs uppercase tracking-[0.24em] text-ink-muted mb-1"
        >
          {t('quiz.university')}
        </motion.p>
        <motion.h1
          variants={folioItem}
          className="text-2xl font-old-standard tracking-[0.12em] uppercase text-ink"
        >
          {t('quizResult.title')}
        </motion.h1>

        <motion.div variants={folioItem}>
          <RuleDivider className="my-4" width="sm" />
        </motion.div>

        <motion.div
          initial={{ opacity: 0, scale: 0.88 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.48, delay: 0.12, ease: EASE_FOLIO }}
          className="my-5"
        >
          <div className="text-7xl font-old-standard text-oxblood leading-none tabular-nums mb-2">
            {percentage}%
          </div>
          <p className="text-lg font-garamond text-ink tabular-nums">
            {t('quizResult.scoreSummary', {
              correct: correctCount,
              total: totalQuestions,
            })}
          </p>
          {hasValidXp && (
            <p className="text-base font-garamond font-semibold text-ochre mt-1.5 tabular-nums">
              {t('quizResult.xpEarned', { xp: quizState.xp!.total })}
            </p>
          )}
        </motion.div>

        <motion.p
          variants={folioItem}
          className="text-base font-garamond italic text-ink-soft leading-relaxed mb-6"
        >
          {getMessage()}
        </motion.p>

        {/* Per-question review strip */}
        {questions.length > 0 && (
          <motion.section
            variants={folioItem}
            aria-label={t('quizResult.review')}
            className="text-left mb-5"
          >
            <div className="flex items-center gap-3 mb-2.5">
              <span className="flex-1 h-px bg-ink/18" />
              <h2 className="text-[11px] font-old-standard uppercase tracking-[0.22em] text-ink-soft">
                {t('quizResult.review')}
              </h2>
              <span className="flex-1 h-px bg-ink/18" />
            </div>

            <ul className="divide-y divide-ink/12 border-y border-ink/18 bg-vellum-tint/40">
              {questions.map((q, index) => {
                const answeredCorrectly = correctAnswersArray[index] === true;
                const answeredIncorrectly = correctAnswersArray[index] === false;
                const revealed = quizState.revealedSpecies?.[index] || null;
                const speciesId =
                  revealed?.species_id ?? (typeof q.species === 'number' ? q.species : null);
                const speciesName =
                  revealed?.species_name ||
                  q.species_name ||
                  t('quizResult.speciesFallback', { index: index + 1 });
                const scientificName = revealed?.scientific_name || '';

                const rowContent = (
                  <div className="flex items-center gap-2.5 py-2.5 px-2.5">
                    <span
                      className={`w-5 h-5 rounded-full flex items-center justify-center flex-shrink-0 ${
                        answeredCorrectly
                          ? 'bg-verdigris text-vellum-tint'
                          : answeredIncorrectly
                            ? 'bg-madder text-vellum-tint'
                            : 'border border-ink/25 text-ink-muted'
                      }`}
                      aria-label={
                        answeredCorrectly
                          ? t('quizResult.correctAria')
                          : answeredIncorrectly
                            ? t('quizResult.incorrectAria')
                            : t('quizResult.unansweredAria')
                      }
                    >
                      {answeredCorrectly ? (
                        <CheckIcon size={11} />
                      ) : answeredIncorrectly ? (
                        <CloseIcon size={10} />
                      ) : (
                        <span className="text-[10px] leading-none">–</span>
                      )}
                    </span>

                    <QuestionTypeBadgeIcon type={q.question_type} />

                    <div className="min-w-0 flex-1">
                      <p
                        className={`font-garamond text-[16px] leading-tight truncate ${
                          answeredIncorrectly
                            ? 'text-madder font-medium'
                            : 'text-ink'
                        }`}
                      >
                        {speciesName}
                      </p>
                      {scientificName && (
                        <p className="font-garamond italic text-xs text-ink-muted truncate">
                          {scientificName}
                        </p>
                      )}
                    </div>

                    {speciesId !== null && (
                      <span className="inline-flex items-center gap-0.5 text-xs font-garamond text-oxblood flex-shrink-0">
                        <span>{answeredIncorrectly ? t('quizResult.review') : t('common.view')}</span>
                        <ChevronRightIcon size={13} />
                      </span>
                    )}
                  </div>
                );

                return (
                  <li key={q.id}>
                    {speciesId !== null ? (
                      <Link
                        href={`/species/detail?id=${speciesId}`}
                        className="block hover:bg-vellum-tint/80 transition-colors"
                      >
                        {rowContent}
                      </Link>
                    ) : (
                      rowContent
                    )}
                  </li>
                );
              })}
            </ul>
          </motion.section>
        )}

        {/* Spaced-repetition cue + refreshed due count */}
        <motion.div
          variants={folioItem}
          className="mb-6 px-3 py-2.5 rounded-[2px] border border-ink/16 bg-vellum-tint/55 text-center space-y-1"
        >
          <p className="font-garamond italic text-[15px] text-ink-soft leading-snug">
            {missedCount > 0 ? t('quizResult.srMissed') : t('quizResult.srAllGood')}
          </p>
          {stats && (
            <p className="font-garamond text-xs text-ink-muted tabular-nums">
              <strong className={stats.due_count > 0 ? 'text-oxblood font-semibold' : 'text-ink font-medium'}>
                {stats.due_count}
              </strong>{' '}
              {t('quiz.due')} ·{' '}
              <strong className="text-verdigris-dark font-semibold">
                {stats.mastered_count}
              </strong>{' '}
              {t('quiz.mastered')}
            </p>
          )}
        </motion.div>

        <motion.div variants={folioItem} className="flex flex-col gap-3">
          <button
            type="button"
            onClick={handleSitAnotherPaper}
            className="btn-primary text-lg py-3 w-full"
          >
            {t('quizResult.newQuiz')}
          </button>
          <button
            type="button"
            onClick={handleFinish}
            className="btn-secondary text-lg py-3 w-full"
          >
            {t('quizResult.backHome')}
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
