'use client';

import { useEffect, useState, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import Image from 'next/image';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useQuiz, QuestionDifficulty, QuestionType } from '@/contexts/QuizContext';
import { useHtmlBackground } from '@/lib/useHtmlBackground';
import { resolveMediaUrl } from '@/lib/media';
import TopBar from '@/components/ui/TopBar';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import {
  CheckIcon,
  CloseIcon,
  FeatherIcon,
  MagnifierIcon,
} from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, modalBackdrop, plateReveal, SPRING_TACTILE } from '@/lib/motion';
import { getDifficultyLabel, Language, translate, TranslationKey, useT } from '@/lib/i18n';

const POSITIVE_FEEDBACK_KEYS: TranslationKey[] = [
  'quizQuestion.positive1',
  'quizQuestion.positive2',
  'quizQuestion.positive3',
  'quizQuestion.positive4',
  'quizQuestion.positive5',
];

const NEGATIVE_FEEDBACK_KEYS: TranslationKey[] = [
  'quizQuestion.negative1',
  'quizQuestion.negative2',
  'quizQuestion.negative3',
  'quizQuestion.negative4',
  'quizQuestion.negative5',
];

const CHOICE_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];

const DIFFICULTY_META: Record<QuestionDifficulty, { xp: number; className: string }> = {
  Easy: {
    xp: 5,
    className: 'bg-verdigris-soft/90 text-verdigris-dark border-verdigris/35',
  },
  Medium: {
    xp: 10,
    className: 'bg-ochre-soft/90 text-ochre border-ochre/35',
  },
  Hard: {
    xp: 20,
    className: 'bg-oxblood-soft/95 text-oxblood border-oxblood/35',
  },
};

function getFeedbackText(seed: number, positive: boolean, language: Language): string {
  const arr = positive ? POSITIVE_FEEDBACK_KEYS : NEGATIVE_FEEDBACK_KEYS;
  return translate(language, arr[Math.abs(seed) % arr.length]);
}

function QuizQuestionContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();
  const { t, language } = useT();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [imageLoadFailed, setImageLoadFailed] = useState(false);
  useHtmlBackground('2');

  const questionId = Number(searchParams.get('id') || 0);
  const question = quizState.quiz?.multiple_choice_questions[questionId];

  useEffect(() => {
    setSubmitError(null);
    setLightboxOpen(false);
    setImageLoadFailed(false);
  }, [questionId]);

  // Close field-photograph lightbox on Escape
  useEffect(() => {
    if (!lightboxOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setLightboxOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [lightboxOpen]);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    if (!quizState.quiz || !question) {
      router.replace('/quiz');
      return;
    }
  }, [authState.isLoading, authState.userToken, quizState.quiz, question, router]);

  if (authState.isLoading || !authState.userToken || !quizState.quiz || !question) return null;

  const totalQuestions = quizState.quiz.multiple_choice_questions.length;
  const hasSelected = quizState.answers[questionId] !== null;
  const hasAnswered = quizMethods.isQuestionAnswered(quizState, questionId);
  const isCorrect = quizMethods.isAnswerCorrect(quizState, questionId);

  const questionType: QuestionType = question.question_type || 'text';
  const isVisualPlate = questionType === 'visual_plate';
  const isVisualPhoto = questionType === 'visual_photo';
  const isVisual = isVisualPlate || isVisualPhoto;

  const difficulty: QuestionDifficulty = question.difficulty || 'Medium';
  const difficultyMeta = DIFFICULTY_META[difficulty] || DIFFICULTY_META.Medium;
  const resolvedImageUrl = isVisual ? resolveMediaUrl(question.image_url) : null;

  // Derive feedback and revealed specimen directly from quizState so navigating Back
  // to an already-answered question displays its saved result and never soft-locks.
  const revealed = hasAnswered ? quizState.revealedSpecies?.[questionId] || null : null;
  const revealedSpeciesId = hasAnswered
    ? revealed?.species_id ?? (typeof question.species === 'number' ? question.species : null)
    : null;
  const revealedSpeciesName = hasAnswered
    ? revealed?.species_name || (!isVisual ? question.species_name : '')
    : '';
  const revealedScientificName = hasAnswered ? revealed?.scientific_name || '' : '';

  const feedback = hasAnswered
    ? {
        correct: isCorrect,
        text: getFeedbackText(quizState.quiz.id + questionId, isCorrect, language),
      }
    : null;

  const progressPct = ((questionId + (feedback ? 1 : 0)) / totalQuestions) * 100;

  const handleSelectAnswer = (answerId: number) => {
    if (hasAnswered || isSubmitting) return;
    setSubmitError(null);
    quizMethods.selectQuestion(questionId, answerId);
  };

  const handleAdvance = () => {
    if (questionId < totalQuestions - 1) {
      router.push(`/quiz/question?id=${questionId + 1}`);
    } else {
      router.replace('/quiz/result');
    }
  };

  const handleCheck = async () => {
    if (isSubmitting) return;

    if (feedback) {
      handleAdvance();
      return;
    }

    if (!hasSelected) return;

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const correctAnswers = await quizMethods.answerQuiz(quizState);
      if (!correctAnswers) {
        setSubmitError(t('quizQuestion.verifyError'));
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="page-background-2 min-h-screen flex flex-col">
      <TopBar
        onBack={() => router.replace('/quiz')}
        backVariant="close"
        title={t('quizQuestion.header', { current: questionId + 1, total: totalQuestions })}
      />

      {/* Hairline progress rule integrated right under header */}
      <div className="w-full h-[2px] bg-ink/10 overflow-hidden">
        <motion.div
          initial={false}
          animate={{ width: `${Math.max(8, progressPct)}%` }}
          transition={{ duration: 0.45, ease: EASE_FOLIO }}
          className="h-full bg-oxblood"
        />
      </div>

      {/* Extra bottom padding when feedback drawer is open so choices are never covered */}
      <motion.div
        key={questionId}
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.36, ease: EASE_FOLIO }}
        className={`flex-1 flex flex-col max-w-md w-full mx-auto px-5 pt-5 ${
          feedback ? 'pb-64' : 'pb-8'
        }`}
      >
        {/* Difficulty / XP archival stamp & subtle question type label */}
        <div className="flex items-center justify-center gap-2 mb-3 flex-wrap">
          <span
            className={`inline-flex items-center px-2.5 py-0.5 rounded-[2px] border text-[11px] font-old-standard uppercase tracking-[0.14em] tabular-nums ${difficultyMeta.className}`}
          >
            {getDifficultyLabel(difficulty, language)} · {difficultyMeta.xp} XP
          </span>
          {isVisualPlate && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] border border-ink/18 bg-vellum-tint/65 text-[11px] font-old-standard uppercase tracking-[0.14em] text-ink-soft">
              <FeatherIcon size={11} className="text-oxblood/80" />
              <span>{t('quizQuestion.illustration')}</span>
            </span>
          )}
          {isVisualPhoto && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] border border-ink/18 bg-vellum-tint/65 text-[11px] font-old-standard uppercase tracking-[0.14em] text-ink-soft">
              <MagnifierIcon size={11} className="text-prussian/85" />
              <span>{t('quizQuestion.yourPhoto')}</span>
            </span>
          )}
        </div>

        {/* Text questions show species name header; visual questions hide it completely */}
        {!isVisual && question.species_name && (
          <p className="font-garamond italic text-base text-center text-ink-muted mb-2">
            {question.species_name}
          </p>
        )}

        {/* Archival copperplate specimen frame for visual_plate */}
        {isVisualPlate && (
          <motion.div
            variants={plateReveal}
            initial="hidden"
            animate="visible"
            className="relative mb-4 px-3 py-3"
          >
            {/* Copperplate corner registration marks */}
            <span
              className="pointer-events-none absolute top-0 left-0 w-3.5 h-3.5 border-t border-l border-ink/30"
              aria-hidden="true"
            />
            <span
              className="pointer-events-none absolute top-0 right-0 w-3.5 h-3.5 border-t border-r border-ink/30"
              aria-hidden="true"
            />
            <span
              className="pointer-events-none absolute bottom-0 left-0 w-3.5 h-3.5 border-b border-l border-ink/30"
              aria-hidden="true"
            />
            <span
              className="pointer-events-none absolute bottom-0 right-0 w-3.5 h-3.5 border-b border-r border-ink/30"
              aria-hidden="true"
            />

            {resolvedImageUrl && !imageLoadFailed ? (
              <div className="w-full aspect-[4/3] max-h-[235px] relative">
                <Image
                  key={resolvedImageUrl}
                  src={resolvedImageUrl}
                  alt={t('quizQuestion.illustrationAlt')}
                  fill
                  className="object-contain drop-shadow-[0_10px_18px_rgba(36,25,17,0.15)]"
                  onError={() => setImageLoadFailed(true)}
                  priority
                />
              </div>
            ) : (
              <div className="w-full aspect-[4/3] max-h-[220px] flex items-center justify-center border border-dashed border-ink/20 bg-vellum-tint/35">
                <p className="font-garamond italic text-sm text-ink-muted">
                  {t('quizQuestion.illustrationUnavailable')}
                </p>
              </div>
            )}
          </motion.div>
        )}

        {/* Tipped-in field photograph with tap-to-zoom lightbox for visual_photo */}
        {isVisualPhoto && (
          <motion.div
            variants={plateReveal}
            initial="hidden"
            animate="visible"
            className="mb-4"
          >
            {resolvedImageUrl && !imageLoadFailed ? (
              <button
                type="button"
                onClick={() => setLightboxOpen(true)}
                aria-label={t('quizQuestion.viewPhotoAria')}
                className="w-full aspect-[4/3] max-h-[235px] relative bg-vellum-tint p-1.5 border border-ink/22 shadow-[0_4px_14px_-4px_rgba(36,25,17,0.22)] cursor-pointer group block"
              >
                <div className="relative w-full h-full overflow-hidden">
                  <Image
                    key={resolvedImageUrl}
                    src={resolvedImageUrl}
                    alt={t('quizQuestion.photoAlt')}
                    fill
                    className="object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                    onError={() => setImageLoadFailed(true)}
                    priority
                  />
                  <span className="absolute bottom-2 right-2 inline-flex items-center gap-1 px-2 py-0.5 rounded-[2px] bg-ink/75 text-vellum-tint text-[11px] font-garamond tracking-wide backdrop-blur-[2px]">
                    <MagnifierIcon size={11} />
                    <span>{t('quizQuestion.tapToZoom')}</span>
                  </span>
                </div>
              </button>
            ) : (
              <div className="w-full aspect-[4/3] max-h-[220px] flex items-center justify-center bg-vellum-tint/50 border border-ink/20">
                <p className="font-garamond italic text-sm text-ink-muted">
                  {t('quizQuestion.photoUnavailable')}
                </p>
              </div>
            )}
          </motion.div>
        )}

        <h1
          className={`font-old-standard text-center text-ink leading-[1.4] px-1 ${
            isVisual ? 'text-[20px] mb-5' : 'text-[23px] mb-7'
          }`}
        >
          {question.question}
        </h1>

        <div className="space-y-3 w-full">
          {question.choices.map((choice, index) => {
            const isSelected = quizMethods.isQuestionSelected(quizState, questionId, index);
            const correctChoice = quizState.correctChoices?.[questionId];
            const showCorrect = feedback && correctChoice === index;
            const showWrong = feedback && isSelected && !feedback.correct;

            return (
              <motion.button
                key={index}
                type="button"
                whileTap={hasAnswered ? undefined : { scale: 0.985 }}
                transition={SPRING_TACTILE}
                onClick={() => handleSelectAnswer(index)}
                disabled={hasAnswered}
                aria-pressed={isSelected}
                className={`w-full px-4 py-3.5 rounded-[3px] text-left transition-all duration-200 flex items-center gap-3.5 border ${
                  showCorrect
                    ? 'bg-verdigris-soft/95 border-verdigris text-verdigris-dark'
                    : showWrong
                      ? 'bg-madder-soft/95 border-madder text-madder'
                      : isSelected
                        ? 'bg-prussian-soft/95 border-prussian text-prussian shadow-[inset_3px_0_0_#244b6e]'
                        : 'bg-vellum-tint/65 border-ink/22 text-ink hover:bg-vellum-tint/90 hover:border-ink/45'
                }`}
              >
                <span
                  className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-old-standard flex-shrink-0 border transition-colors ${
                    showCorrect
                      ? 'bg-verdigris text-vellum-tint border-verdigris'
                      : showWrong
                        ? 'bg-madder text-vellum-tint border-madder'
                        : isSelected
                          ? 'bg-prussian text-vellum-tint border-prussian'
                          : 'bg-transparent text-ink-soft border-ink/28'
                  }`}
                >
                  {showCorrect ? (
                    <CheckIcon size={13} />
                  ) : showWrong ? (
                    <CloseIcon size={12} />
                  ) : (
                    CHOICE_LETTERS[index] || index + 1
                  )}
                </span>
                <span className="font-garamond text-[18px] leading-snug flex-1">
                  {choice}
                </span>
              </motion.button>
            );
          })}
        </div>

        {submitError && (
          <p role="alert" className="text-center font-garamond italic text-base text-madder mt-4">
            {submitError}
          </p>
        )}

        {!feedback && (
          <div className="mt-auto pt-7">
            <button
              type="button"
              onClick={handleCheck}
              disabled={!hasSelected || isSubmitting}
              className="w-full btn-primary text-lg py-3.5"
            >
              {isSubmitting ? t('quizQuestion.checking') : t('quizQuestion.checkAnswer')}
            </button>
          </div>
        )}
      </motion.div>

      {/* Post-answer feedback drawer (derived from saved quizState) */}
      <AnimatePresence>
        {feedback && (
          <motion.div
            initial={{ y: '100%' }}
            animate={{ y: 0 }}
            exit={{ y: '100%' }}
            transition={{ duration: 0.32, ease: EASE_FOLIO }}
            role="status"
            aria-live="polite"
            className={`fixed bottom-0 left-0 right-0 z-30 border-t-2 px-5 pt-4 shadow-folio-lg ${
              feedback.correct
                ? 'bg-[#edf3ed] border-verdigris'
                : 'bg-[#f7eae7] border-madder'
            }`}
            style={{ paddingBottom: 'max(env(safe-area-inset-bottom, 20px), 20px)' }}
          >
            <div className="max-w-md mx-auto">
              <div className="flex items-start gap-3 mb-3">
                <span
                  className={`w-7 h-7 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5 text-vellum-tint ${
                    feedback.correct ? 'bg-verdigris' : 'bg-madder'
                  }`}
                >
                  {feedback.correct ? <CheckIcon size={14} /> : <CloseIcon size={13} />}
                </span>
                <div className="min-w-0 flex-1">
                  <p
                    className={`font-garamond text-lg font-medium leading-snug ${
                      feedback.correct ? 'text-verdigris-dark' : 'text-madder'
                    }`}
                  >
                    {feedback.text}
                  </p>
                  {(revealedSpeciesName || revealedScientificName) && (
                    <div className="mt-1.5 flex items-baseline justify-between gap-2 flex-wrap border-t border-ink/12 pt-1.5">
                      <div className="min-w-0">
                        {revealedSpeciesName && (
                          <span className="font-old-standard text-[15px] text-ink">
                            {revealedSpeciesName}
                          </span>
                        )}
                        {revealedScientificName && (
                          <span className="font-garamond italic text-sm text-ink-muted ml-1.5">
                            {revealedScientificName}
                          </span>
                        )}
                      </div>
                      {revealedSpeciesId !== null && (
                        <Link
                          href={`/species/detail?id=${revealedSpeciesId}`}
                          className="font-garamond text-sm font-medium text-oxblood hover:underline underline-offset-2 flex-shrink-0"
                        >
                          {t('quizQuestion.viewSpecies')}
                        </Link>
                      )}
                    </div>
                  )}
                  {!revealedSpeciesName &&
                    !revealedScientificName &&
                    revealedSpeciesId !== null && (
                      <div className="mt-1.5">
                        <Link
                          href={`/species/detail?id=${revealedSpeciesId}`}
                          className="font-garamond text-sm font-medium text-oxblood hover:underline underline-offset-2"
                        >
                          {t('quizQuestion.viewSpecies')}
                        </Link>
                      </div>
                    )}
                </div>
              </div>
              <button
                type="button"
                onClick={handleAdvance}
                className={`w-full py-3 rounded-[3px] font-garamond font-medium text-lg text-vellum-tint transition-opacity hover:opacity-95 ${
                  feedback.correct ? 'bg-verdigris' : 'bg-madder'
                }`}
              >
                {questionId >= totalQuestions - 1
                  ? t('quizQuestion.viewResults')
                  : feedback.correct
                    ? t('common.continue')
                    : t('quizQuestion.gotIt')}
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Full-size tap-to-zoom lightbox for field photographs */}
      <AnimatePresence>
        {lightboxOpen && isVisualPhoto && resolvedImageUrl && (
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={t('quizQuestion.photoPreviewAria')}
            variants={modalBackdrop}
            initial="hidden"
            animate="visible"
            exit="exit"
            className="fixed inset-0 z-[1000] bg-ink/90 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => setLightboxOpen(false)}
          >
            <button
              type="button"
              aria-label={t('quizQuestion.closePhotoPreviewAria')}
              className="absolute top-4 right-4 w-10 h-10 rounded-full bg-vellum/15 hover:bg-vellum/25 text-vellum-tint flex items-center justify-center z-10 transition-colors"
              onClick={() => setLightboxOpen(false)}
            >
              <CloseIcon size={20} />
            </button>
            <motion.div
              initial={{ scale: 0.94, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.96, opacity: 0 }}
              transition={{ duration: 0.25, ease: EASE_FOLIO }}
              className="relative w-full h-full max-w-4xl max-h-[86vh]"
              onClick={(e) => e.stopPropagation()}
            >
              <Image
                src={resolvedImageUrl}
                alt={t('quizQuestion.photoAlt')}
                fill
                className="object-contain"
              />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function QuizQuestionPage() {
  return (
    <Suspense
      fallback={
        <div className="page-background-2 min-h-screen flex items-center justify-center">
          <LoadingSpinner />
        </div>
      }
    >
      <QuizQuestionContent />
    </Suspense>
  );
}
