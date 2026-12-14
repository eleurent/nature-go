'use client';

import { useEffect, useState, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useQuiz } from '@/contexts/QuizContext';
import { useHtmlBackground } from '@/lib/useHtmlBackground';
import TopBar from '@/components/ui/TopBar';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { CheckIcon, CloseIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, SPRING_TACTILE } from '@/lib/motion';

const POSITIVE_FEEDBACK = [
  'Splendid — you know your specimens well.',
  'Quite right. A well-reasoned answer.',
  'Correct. Sharp observation.',
  'Well done — full marks for that one.',
  'Spot on. Your field notes are paying off.',
];

const NEGATIVE_FEEDBACK = [
  'Not quite right this time.',
  'Close, though the mark lies elsewhere.',
  'I am afraid that is not the right answer.',
  'Not this one — worth another look in your notes.',
  'Incorrect, though a reasonable guess.',
];

const CHOICE_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];

function getFeedbackText(seed: number, positive: boolean): string {
  const arr = positive ? POSITIVE_FEEDBACK : NEGATIVE_FEEDBACK;
  return arr[Math.abs(seed) % arr.length];
}

function QuizQuestionContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  useHtmlBackground('2');

  const questionId = Number(searchParams.get('id') || 0);
  const question = quizState.quiz?.multiple_choice_questions[questionId];

  useEffect(() => {
    setSubmitError(null);
  }, [questionId]);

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

  // Derive feedback directly from quizState so navigating Back to an already-answered
  // question displays its saved result and never soft-locks.
  const feedback = hasAnswered
    ? {
        correct: isCorrect,
        text: getFeedbackText(quizState.quiz.id + questionId, isCorrect),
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
        setSubmitError('Could not verify your answer. Please try again.');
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
        title={`Question ${questionId + 1} of ${totalQuestions}`}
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
        className={`flex-1 flex flex-col max-w-md w-full mx-auto px-5 pt-7 ${
          feedback ? 'pb-48' : 'pb-8'
        }`}
      >
        <p className="font-garamond italic text-base text-center text-ink-muted mb-2.5">
          {question.species_name}
        </p>

        <h1 className="text-[23px] font-old-standard text-center text-ink leading-[1.45] mb-8 px-1">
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
          <div className="mt-auto pt-8">
            <button
              type="button"
              onClick={handleCheck}
              disabled={!hasSelected || isSubmitting}
              className="w-full btn-primary text-lg py-3.5"
            >
              {isSubmitting ? 'Checking...' : 'Check answer'}
            </button>
          </div>
        )}
      </motion.div>

      <AnimatePresence>
        {feedback && (
          <motion.div
            initial={{ y: '100%' }}
            animate={{ y: 0 }}
            exit={{ y: '100%' }}
            transition={{ duration: 0.32, ease: EASE_FOLIO }}
            role="status"
            aria-live="polite"
            className={`fixed bottom-0 left-0 right-0 z-30 border-t-2 px-5 pt-5 shadow-folio-lg ${
              feedback.correct
                ? 'bg-[#edf3ed] border-verdigris'
                : 'bg-[#f7eae7] border-madder'
            }`}
            style={{ paddingBottom: 'max(env(safe-area-inset-bottom, 22px), 22px)' }}
          >
            <div className="max-w-md mx-auto">
              <div className="flex items-start gap-3 mb-4">
                <span
                  className={`w-7 h-7 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5 text-vellum-tint ${
                    feedback.correct ? 'bg-verdigris' : 'bg-madder'
                  }`}
                >
                  {feedback.correct ? <CheckIcon size={14} /> : <CloseIcon size={13} />}
                </span>
                <p
                  className={`font-garamond text-lg font-medium leading-snug ${
                    feedback.correct ? 'text-verdigris-dark' : 'text-madder'
                  }`}
                >
                  {feedback.text}
                </p>
              </div>
              <button
                type="button"
                onClick={handleAdvance}
                className={`w-full py-3 rounded-[3px] font-garamond font-medium text-lg text-vellum-tint transition-opacity hover:opacity-95 ${
                  feedback.correct ? 'bg-verdigris' : 'bg-madder'
                }`}
              >
                {questionId >= totalQuestions - 1
                  ? 'View results'
                  : feedback.correct
                    ? 'Continue'
                    : 'Got it'}
              </button>
            </div>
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
