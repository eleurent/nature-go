'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import {
  useQuiz,
  QuizMode,
  QuizSpeciesType,
} from '@/contexts/QuizContext';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import {
  BirdIcon,
  ChevronRightIcon,
  FeatherIcon,
  InsectIcon,
  LeafIcon,
  MagnifierIcon,
} from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';

const toRomanNumeral = (num: number): string => {
  const lookup: [string, number][] = [
    ['M', 1000], ['CM', 900], ['D', 500], ['CD', 400],
    ['C', 100], ['XC', 90], ['L', 50], ['XL', 40],
    ['X', 10], ['IX', 9], ['V', 5], ['IV', 4], ['I', 1],
  ];
  return lookup.reduce((acc, [k, v]) => {
    acc += k.repeat(Math.floor(num / v));
    num = num % v;
    return acc;
  }, '');
};

const PAPER_MODES: { value: QuizMode; label: string }[] = [
  { value: 'mixed', label: 'Mixed Paper' },
  { value: 'visual', label: 'Visual Plates' },
  { value: 'text', label: 'Natural History' },
];

const DISCIPLINES: { value: QuizSpeciesType | null; label: string }[] = [
  { value: null, label: 'All' },
  { value: 'bird', label: 'Birds' },
  { value: 'plant', label: 'Plants' },
  { value: 'insect', label: 'Insects' },
];

type SyllabusEntry =
  | { kind: 'species'; key: string; species: number; label: string }
  | { kind: 'visual_plate'; key: string; label: string; count: number }
  | { kind: 'visual_photo'; key: string; label: string; count: number };

export default function QuizPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();

  const [selectedMode, setSelectedMode] = useState<QuizMode>('mixed');
  const [selectedDiscipline, setSelectedDiscipline] = useState<QuizSpeciesType | null>(null);
  const [isStartingFresh, setIsStartingFresh] = useState(false);
  const hasInitializedRef = useRef(false);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }

    quizMethods.fetchStats();
    quizMethods.fetchQuiz().then((loaded) => {
      if (!hasInitializedRef.current && loaded?.mode) {
        setSelectedMode(loaded.mode);
      }
      hasInitializedRef.current = true;
    });
  }, [authState.isLoading, authState.userToken, router, quizMethods]);

  if (authState.isLoading || !authState.userToken) return null;

  const questions = quizState.quiz?.multiple_choice_questions || [];
  const totalQuestions = questions.length;
  const answeredCount = quizState.correctAnswers.filter((a) => typeof a === 'boolean').length;
  const isInProgress = totalQuestions > 0 && answeredCount > 0 && answeredCount < totalQuestions;
  const hasQuiz = totalQuestions > 0;

  // Build spoiler-free syllabus:
  // - List species names ONLY for `text` questions (never for visual questions!)
  // - Summarize visual questions without leaking any species names
  const syllabusEntries: SyllabusEntry[] = [];
  const seenTextSpecies = new Set<number>();
  let visualPlateCount = 0;
  let visualPhotoCount = 0;

  for (const q of questions) {
    const qType = q.question_type || 'text';
    if (qType === 'visual_plate') {
      visualPlateCount += 1;
    } else if (qType === 'visual_photo') {
      visualPhotoCount += 1;
    } else if (q.species_name && q.species_name.trim() && !seenTextSpecies.has(q.species)) {
      seenTextSpecies.add(q.species);
      syllabusEntries.push({
        kind: 'species',
        key: `species-${q.species}`,
        species: q.species,
        label: q.species_name,
      });
    }
  }

  if (visualPlateCount > 0) {
    syllabusEntries.push({
      kind: 'visual_plate',
      key: 'visual-plates',
      label: visualPlateCount === 1 ? 'Visual Specimen Plate' : 'Visual Specimen Plates',
      count: visualPlateCount,
    });
  }

  if (visualPhotoCount > 0) {
    syllabusEntries.push({
      kind: 'visual_photo',
      key: 'visual-photos',
      label: visualPhotoCount === 1 ? 'Field Photograph' : 'Field Photographs',
      count: visualPhotoCount,
    });
  }

  const currentQuizMode: QuizMode = quizState.quiz?.mode || 'mixed';
  const selectionDiffersFromInProgress =
    isInProgress && (selectedMode !== currentQuizMode || selectedDiscipline !== null);

  const handleSelectMode = (mode: QuizMode) => {
    if (mode === selectedMode && hasQuiz) return;
    setSelectedMode(mode);
    if (!isInProgress) {
      quizMethods.fetchQuiz({
        mode,
        species_type: selectedDiscipline,
        force_new: false,
      });
    }
  };

  const handleSelectDiscipline = (discipline: QuizSpeciesType | null) => {
    if (discipline === selectedDiscipline && hasQuiz) return;
    setSelectedDiscipline(discipline);
    if (!isInProgress) {
      quizMethods.fetchQuiz({
        mode: selectedMode,
        species_type: discipline,
        force_new: false,
      });
    }
  };

  const handleResumeOrStart = () => {
    const firstUnanswered = quizState.correctAnswers.findIndex((a) => typeof a !== 'boolean');
    const startIdx = firstUnanswered >= 0 ? firstUnanswered : 0;
    router.push(`/quiz/question?id=${startIdx}`);
  };

  const handleStartFreshPaper = async () => {
    setIsStartingFresh(true);
    try {
      const freshQuiz = await quizMethods.fetchQuiz({
        mode: selectedMode,
        species_type: selectedDiscipline,
        force_new: true,
      });
      if (freshQuiz && freshQuiz.multiple_choice_questions.length > 0) {
        router.push('/quiz/question?id=0');
      }
    } finally {
      setIsStartingFresh(false);
    }
  };

  const handleResetFilters = () => {
    setSelectedMode('mixed');
    setSelectedDiscipline(null);
    quizMethods.fetchQuiz({ mode: 'mixed', species_type: null, force_new: false });
  };

  const examYear = new Date().getFullYear() - 200;
  const stats = quizState.stats;
  const hasNonDefaultFilter = selectedMode !== 'mixed' || selectedDiscipline !== null;

  return (
    <div className="page-background min-h-screen flex flex-col">
      <TopBar onBack={() => router.push('/home')} title="University" />

      <div className="flex-1 flex flex-col items-center justify-center px-5 pb-12 pt-4">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: EASE_FOLIO }}
          className="folio-double-frame px-5 py-8 sm:px-8 max-w-md w-full"
        >
          <p className="text-[12px] font-old-standard tracking-[0.28em] uppercase text-center text-ink-soft mb-2">
            University of Oxford
          </p>

          <RuleDivider className="my-3.5" width="sm" />

          <h1 className="text-[26px] font-old-standard tracking-[0.12em] uppercase text-center text-ink leading-snug mb-1">
            Examination papers
          </h1>
          <p className="text-base font-garamond italic text-center text-ink-muted mb-5 tabular-nums">
            For the year {examYear}
          </p>

          {/* Archival Mastery Ledger Strip */}
          {stats && (
            <div
              aria-label="Mastery ledger"
              className="mb-5 py-2 px-3 rounded-[2px] border-y border-ink/18 bg-vellum-tint/45 text-center font-garamond text-[15px] text-ink-soft tabular-nums flex items-center justify-center flex-wrap gap-x-2 gap-y-0.5"
            >
              <span>
                <strong
                  className={`font-semibold ${
                    stats.due_count > 0 ? 'text-oxblood' : 'text-ink'
                  }`}
                >
                  {stats.due_count}
                </strong>{' '}
                due for review
              </span>
              <span className="text-ink/30" aria-hidden="true">·</span>
              <span>
                <strong className="font-semibold text-verdigris-dark">
                  {stats.mastered_count}
                </strong>{' '}
                mastered
              </span>
              <span className="text-ink/30" aria-hidden="true">·</span>
              <span>
                <strong className="font-medium text-ink">
                  {stats.total_cards}
                </strong>{' '}
                {stats.total_cards === 1 ? 'total card' : 'total cards'}
              </span>
            </div>
          )}

          {/* 3-way Paper Mode selector */}
          <div className="mb-4">
            <p className="text-[11px] font-old-standard uppercase tracking-[0.22em] text-ink-muted text-center mb-2">
              Paper Mode
            </p>
            <div
              role="group"
              aria-label="Paper mode"
              className="grid grid-cols-3 gap-1.5"
            >
              {PAPER_MODES.map((modeOption) => {
                const isActive = selectedMode === modeOption.value;
                return (
                  <button
                    key={modeOption.value}
                    type="button"
                    aria-pressed={isActive}
                    disabled={quizState.isLoading || isStartingFresh}
                    onClick={() => handleSelectMode(modeOption.value)}
                    className={`px-2 py-2 rounded-[3px] border text-[13px] sm:text-sm font-garamond leading-tight transition-all duration-150 ${
                      isActive
                        ? 'bg-oxblood text-vellum-tint border-oxblood-dark shadow-sm font-medium'
                        : 'bg-vellum-tint/55 text-ink-soft border-ink/22 hover:border-ink/45 hover:text-ink'
                    }`}
                  >
                    {modeOption.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Optional Discipline filter */}
          <div className="mb-6">
            <div
              role="group"
              aria-label="Discipline filter"
              className="flex items-center justify-center flex-wrap gap-1.5"
            >
              {DISCIPLINES.map((disc) => {
                const isActive = selectedDiscipline === disc.value;
                const typeStats =
                  disc.value && stats?.by_type ? stats.by_type[disc.value] : null;
                return (
                  <button
                    key={disc.label}
                    type="button"
                    aria-pressed={isActive}
                    disabled={quizState.isLoading || isStartingFresh}
                    onClick={() => handleSelectDiscipline(disc.value)}
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-[3px] border text-xs sm:text-[13px] font-garamond transition-all duration-150 tabular-nums ${
                      isActive
                        ? 'bg-ink text-vellum-tint border-ink font-medium'
                        : 'bg-vellum-tint/45 text-ink-soft border-ink/18 hover:border-ink/40 hover:text-ink'
                    }`}
                  >
                    {disc.value === 'bird' && <BirdIcon size={13} />}
                    {disc.value === 'plant' && <LeafIcon size={13} />}
                    {disc.value === 'insect' && <InsectIcon size={13} />}
                    <span>{disc.label}</span>
                    {typeStats && typeStats.total_cards > 0 && (
                      <span
                        className={`text-[11px] ${
                          isActive ? 'text-vellum-tint/80' : 'text-ink-faint'
                        }`}
                      >
                        ({typeStats.total_cards})
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* In-progress notice */}
          {isInProgress && !quizState.isLoading && (
            <div className="mb-4 py-2 px-3 rounded-[2px] border border-ochre/35 bg-ochre-soft/65 text-center font-garamond text-sm text-ink tabular-nums">
              Paper in progress — <strong className="font-semibold text-oxblood">{answeredCount}</strong> of{' '}
              {totalQuestions} answered
            </div>
          )}

          <div className="flex items-center gap-3 mb-3.5">
            <span className="flex-1 h-px bg-ink/18" />
            <h2 className="text-xs font-old-standard uppercase tracking-[0.24em] text-ink-soft">
              Syllabus
            </h2>
            <span className="flex-1 h-px bg-ink/18" />
          </div>

          {quizState.isLoading || isStartingFresh ? (
            <div className="py-10 flex justify-center">
              <LoadingSpinner label="Preparing examination papers..." />
            </div>
          ) : quizState.error ? (
            <div role="alert" className="text-center py-6 mb-4 space-y-4">
              <p className="font-garamond italic text-base text-madder leading-relaxed">
                {quizState.error}
              </p>
              <button
                type="button"
                onClick={() =>
                  quizMethods.fetchQuiz(
                    hasNonDefaultFilter
                      ? {
                          mode: selectedMode,
                          species_type: selectedDiscipline,
                          force_new: false,
                        }
                      : undefined
                  )
                }
                className="btn-secondary text-base py-2 px-6"
              >
                Try again
              </button>
            </div>
          ) : hasQuiz ? (
            <motion.ul
              key={quizState.quiz?.id}
              variants={folioContainer}
              initial="hidden"
              animate="visible"
              className="mb-7 space-y-1"
            >
              {syllabusEntries.map((item, index) => (
                <motion.li key={item.key} variants={folioItem}>
                  {item.kind === 'species' ? (
                    <Link
                      href={`/species/detail?id=${item.species}`}
                      className="group flex items-baseline gap-2.5 py-2 px-1 hover:text-oxblood transition-colors"
                    >
                      <span className="w-7 text-right font-old-standard text-sm text-ink-muted flex-shrink-0">
                        {toRomanNumeral(index + 1)}.
                      </span>
                      <span className="font-garamond text-[18px] text-ink group-hover:text-oxblood transition-colors">
                        {item.label}
                      </span>
                      <span className="ledger-dots" aria-hidden="true" />
                      <ChevronRightIcon
                        size={14}
                        className="text-ink-faint group-hover:text-oxblood group-hover:translate-x-0.5 transition-all self-center flex-shrink-0"
                      />
                    </Link>
                  ) : (
                    <div className="flex items-baseline gap-2.5 py-2 px-1">
                      <span className="w-7 text-right font-old-standard text-sm text-ink-muted flex-shrink-0">
                        {toRomanNumeral(index + 1)}.
                      </span>
                      <span className="inline-flex items-center gap-1.5 font-garamond italic text-[17px] text-ink-soft">
                        {item.kind === 'visual_plate' ? (
                          <FeatherIcon size={13} className="text-oxblood/75 flex-shrink-0" />
                        ) : (
                          <MagnifierIcon size={13} className="text-prussian/80 flex-shrink-0" />
                        )}
                        <span>{item.label}</span>
                      </span>
                      <span className="ledger-dots" aria-hidden="true" />
                      <span className="font-old-standard text-sm text-oxblood tabular-nums flex-shrink-0">
                        (×{item.count})
                      </span>
                    </div>
                  )}
                </motion.li>
              ))}
            </motion.ul>
          ) : (
            <div className="text-center mb-7 py-5 space-y-3">
              <p className="font-garamond italic text-ink-soft leading-relaxed">
                {hasNonDefaultFilter
                  ? 'No examination specimens match this mode and discipline yet.'
                  : 'Before exam season starts, head into the field and record a few observations first.'}
              </p>
              {hasNonDefaultFilter && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="text-sm font-garamond font-medium text-oxblood hover:underline underline-offset-2"
                >
                  Return to Mixed Paper (All)
                </button>
              )}
            </div>
          )}

          {selectionDiffersFromInProgress ? (
            <div className="space-y-2.5">
              <button
                type="button"
                onClick={handleStartFreshPaper}
                disabled={quizState.isLoading || isStartingFresh}
                className="w-full btn-primary text-lg py-3"
              >
                Sit new paper
              </button>
              <button
                type="button"
                onClick={handleResumeOrStart}
                disabled={quizState.isLoading || isStartingFresh}
                className="w-full btn-secondary text-base py-2.5"
              >
                Resume current paper ({answeredCount}/{totalQuestions})
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              <button
                type="button"
                onClick={handleResumeOrStart}
                disabled={quizState.isLoading || isStartingFresh || !hasQuiz}
                className="w-full btn-primary text-lg py-3"
              >
                {isInProgress ? 'Resume examination' : 'Take the exam'}
              </button>
              {isInProgress && (
                <button
                  type="button"
                  onClick={handleStartFreshPaper}
                  disabled={quizState.isLoading || isStartingFresh}
                  className="w-full text-center text-sm font-garamond italic text-ink-muted hover:text-oxblood transition-colors py-1"
                >
                  Or sit a fresh paper instead
                </button>
              )}
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
