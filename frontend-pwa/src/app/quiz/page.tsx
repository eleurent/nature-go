'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useQuiz } from '@/contexts/QuizContext';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { ChevronRightIcon } from '@/components/ui/ArchivalIcons';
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

interface SyllabusSpecies {
  species: number;
  species_name: string;
}

export default function QuizPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { quizState, quizMethods } = useQuiz();

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    quizMethods.fetchQuiz();
  }, [authState.isLoading, authState.userToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleStartQuiz = () => {
    router.push('/quiz/question?id=0');
  };

  if (authState.isLoading || !authState.userToken) return null;

  const syllabusSpecies: SyllabusSpecies[] =
    quizState.quiz?.multiple_choice_questions
      ?.map((q) => ({ species: q.species, species_name: q.species_name }))
      ?.filter((item, index, self) => index === self.findIndex((t) => t.species === item.species)) ||
    [];

  const hasQuiz = syllabusSpecies.length > 0;
  const examYear = new Date().getFullYear() - 200;

  return (
    <div className="page-background min-h-screen flex flex-col">
      <TopBar onBack={() => router.push('/home')} title="University" />

      <div className="flex-1 flex flex-col items-center justify-center px-5 pb-12 pt-4">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: EASE_FOLIO }}
          className="folio-double-frame px-6 py-9 sm:px-8 max-w-md w-full"
        >
          <p className="text-[12px] font-old-standard tracking-[0.28em] uppercase text-center text-ink-soft mb-2">
            University of Oxford
          </p>

          <RuleDivider className="my-4" width="sm" />

          <h1 className="text-[26px] font-old-standard tracking-[0.12em] uppercase text-center text-ink leading-snug mb-1">
            Examination papers
          </h1>
          <p className="text-base font-garamond italic text-center text-ink-muted mb-6 tabular-nums">
            For the year {examYear}
          </p>

          <div className="flex items-center gap-3 mb-4">
            <span className="flex-1 h-px bg-ink/18" />
            <h2 className="text-xs font-old-standard uppercase tracking-[0.24em] text-ink-soft">
              Syllabus
            </h2>
            <span className="flex-1 h-px bg-ink/18" />
          </div>

          {hasQuiz ? (
            <motion.ul
              variants={folioContainer}
              initial="hidden"
              animate="visible"
              className="mb-8 space-y-1"
            >
              {syllabusSpecies.map((item, index) => (
                <motion.li key={item.species} variants={folioItem}>
                  <Link
                    href={`/species/detail?id=${item.species}`}
                    className="group flex items-baseline gap-2.5 py-2 px-1 hover:text-oxblood transition-colors"
                  >
                    <span className="w-7 text-right font-old-standard text-sm text-ink-muted flex-shrink-0">
                      {toRomanNumeral(index + 1)}.
                    </span>
                    <span className="font-garamond text-[18px] text-ink group-hover:text-oxblood transition-colors">
                      {item.species_name}
                    </span>
                    <span className="ledger-dots" aria-hidden="true" />
                    <ChevronRightIcon
                      size={14}
                      className="text-ink-faint group-hover:text-oxblood group-hover:translate-x-0.5 transition-all self-center flex-shrink-0"
                    />
                  </Link>
                </motion.li>
              ))}
            </motion.ul>
          ) : (
            <p className="font-garamond italic text-center text-ink-soft mb-8 py-6 leading-relaxed">
              Before exam season starts, head into the field and record a few observations first.
            </p>
          )}

          <button
            onClick={handleStartQuiz}
            disabled={!hasQuiz}
            className="w-full btn-primary text-lg py-3"
          >
            Take the exam
          </button>
        </motion.div>
      </div>
    </div>
  );
}
