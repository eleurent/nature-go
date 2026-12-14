'use client';

import React, { createContext, useContext, useReducer, useMemo, useRef, ReactNode } from 'react';
import axios from 'axios';
import { api, endpoints } from '@/lib/api';
import { getCurrentLanguage, translate } from '@/lib/i18nCore';
import { GameNotification } from '@/contexts/NotificationContext';
import { Achievements } from '@/lib/AchievementModal';

export type QuestionType = 'text' | 'visual_plate' | 'visual_photo';
export type QuestionDifficulty = 'Easy' | 'Medium' | 'Hard';
export type QuizMode = 'mixed' | 'visual' | 'text';
export type QuizSpeciesType = 'bird' | 'plant' | 'insect';

export interface QuizCreateOptions {
  mode?: QuizMode;
  species_type?: QuizSpeciesType | null;
  force_new?: boolean;
}

export interface Question {
  id: number;
  species: number;
  species_name: string;
  question: string;
  choices: string[];
  question_type?: QuestionType;
  difficulty?: QuestionDifficulty;
  image_url?: string | null;
  correct_answer?: number;
}

export interface RawUserAnswer {
  id?: number;
  quiz?: number;
  question: number;
  user_answer?: number;
  is_correct?: boolean | null;
  correct_choice?: number | null;
  species_id?: number | null;
  species_name?: string | null;
  scientific_name?: string | null;
}

export interface RevealedSpecies {
  species_id: number | null;
  species_name: string;
  scientific_name: string;
}

export interface UniversityTypeStats {
  due_count: number;
  mastered_count: number;
  total_cards: number;
}

export interface UniversityStats {
  due_count: number;
  mastered_count: number;
  total_cards: number;
  by_type: Record<QuizSpeciesType, UniversityTypeStats>;
}

export interface QuizXp {
  total: number;
  breakdown: any[];
}

export interface Quiz {
  id: number;
  user?: number;
  mode?: QuizMode;
  datetime?: string;
  multiple_choice_questions: Question[];
  multiplechoiceuseranswer_set?: RawUserAnswer[];
  xp?: QuizXp | null;
}

export interface QuizState {
  quiz: Quiz | null;
  answers: (number | null)[];
  correctAnswers: (boolean | null)[];
  correctChoices: (number | null)[];
  revealedSpecies: (RevealedSpecies | null)[];
  xp: QuizXp | null;
  achievements: Achievements | null;
  notifications: GameNotification[];
  stats: UniversityStats | null;
  isLoadingStats: boolean;
  isLoading: boolean;
  error: string | null;
  emptyReason: string | null;
}

export interface QuizMethods {
  fetchQuiz: (options?: QuizCreateOptions) => Promise<Quiz | null>;
  fetchStats: () => Promise<UniversityStats | null>;
  selectQuestion: (questionId: number, answerId: number) => void;
  answerQuiz: (state: QuizState) => Promise<(boolean | null)[] | null>;
  isQuestionSelected: (state: QuizState, questionId: number, answerId: number) => boolean;
  isQuestionAnswered: (state: QuizState, questionId: number) => boolean;
  isAnswerCorrect: (state: QuizState, questionId: number) => boolean;
  clearQuiz: () => void;
}

interface QuizContextType {
  quizState: QuizState;
  quizMethods: QuizMethods;
}

const QuizContext = createContext<QuizContextType | undefined>(undefined);

type QuizAction =
  | { type: 'FETCH_START' }
  | { type: 'FETCH_ERROR'; error: string }
  | { type: 'FETCH_EMPTY'; reason: string | null }
  | { type: 'SET_QUIZ'; quiz: Quiz }
  | { type: 'STATS_START' }
  | { type: 'SET_STATS'; stats: UniversityStats }
  | { type: 'STATS_DONE' }
  | { type: 'SELECT_ANSWER'; questionId: number; answerId: number }
  | {
      type: 'SET_CORRECT_ANSWERS';
      correctAnswers: (boolean | null)[];
      correctChoices: (number | null)[];
      revealedSpecies: (RevealedSpecies | null)[];
      xp?: QuizXp | null;
      achievements?: Achievements | null;
      notifications?: GameNotification[];
    }
  | { type: 'CLEAR' };

function mapAnswersByQuestionId(
  questions: Question[],
  rawAnswers: RawUserAnswer[] = []
): {
  answers: (number | null)[];
  correctAnswers: (boolean | null)[];
  correctChoices: (number | null)[];
  revealedSpecies: (RevealedSpecies | null)[];
} {
  const byQuestionId = new Map<number, RawUserAnswer>();
  for (const item of rawAnswers) {
    byQuestionId.set(item.question, item);
  }

  return {
    answers: questions.map((q) => {
      const found = byQuestionId.get(q.id);
      return typeof found?.user_answer === 'number' ? found.user_answer : null;
    }),
    correctAnswers: questions.map((q) => {
      const found = byQuestionId.get(q.id);
      return typeof found?.is_correct === 'boolean' ? found.is_correct : null;
    }),
    correctChoices: questions.map((q) => {
      const found = byQuestionId.get(q.id);
      return typeof found?.correct_choice === 'number' ? found.correct_choice : null;
    }),
    revealedSpecies: questions.map((q) => {
      const found = byQuestionId.get(q.id);
      if (!found || typeof found.is_correct !== 'boolean') return null;
      const speciesId =
        typeof found.species_id === 'number'
          ? found.species_id
          : typeof q.species === 'number'
            ? q.species
            : null;
      const speciesName = (found.species_name || q.species_name || '').trim();
      const scientificName = (found.scientific_name || '').trim();
      if (speciesId === null && !speciesName && !scientificName) return null;
      return {
        species_id: speciesId,
        species_name: speciesName,
        scientific_name: scientificName,
      };
    }),
  };
}

function extractEmptyReason(data: unknown): string | null {
  if (typeof data === 'string' && data.trim()) return data.trim();
  if (Array.isArray(data) && typeof data[0] === 'string' && data[0].trim()) {
    return data[0].trim();
  }
  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>;
    if (typeof record.detail === 'string' && record.detail.trim()) {
      return record.detail.trim();
    }
  }
  return null;
}

const quizReducer = (prevState: QuizState, action: QuizAction): QuizState => {
  switch (action.type) {
    case 'FETCH_START':
      return {
        ...prevState,
        isLoading: true,
        error: null,
        emptyReason: null,
      };
    case 'FETCH_ERROR':
      return {
        ...prevState,
        isLoading: false,
        error: action.error,
      };
    case 'FETCH_EMPTY':
      return {
        ...prevState,
        quiz: null,
        answers: [],
        correctAnswers: [],
        correctChoices: [],
        revealedSpecies: [],
        xp: null,
        achievements: null,
        notifications: [],
        isLoading: false,
        error: null,
        emptyReason: action.reason,
      };
    case 'SET_QUIZ': {
      const questions = action.quiz.multiple_choice_questions || [];
      const mapped = mapAnswersByQuestionId(
        questions,
        action.quiz.multiplechoiceuseranswer_set || []
      );
      const xpData =
        action.quiz.xp && typeof action.quiz.xp.total === 'number'
          ? action.quiz.xp
          : null;
      return {
        ...prevState,
        quiz: action.quiz,
        answers: mapped.answers,
        correctAnswers: mapped.correctAnswers,
        correctChoices: mapped.correctChoices,
        revealedSpecies: mapped.revealedSpecies,
        xp: xpData,
        achievements: null,
        notifications: [],
        isLoading: false,
        error: null,
        emptyReason: null,
      };
    }
    case 'STATS_START':
      return {
        ...prevState,
        isLoadingStats: true,
      };
    case 'SET_STATS':
      return {
        ...prevState,
        stats: action.stats,
        isLoadingStats: false,
      };
    case 'STATS_DONE':
      return {
        ...prevState,
        isLoadingStats: false,
      };
    case 'SELECT_ANSWER': {
      const newAnswers = [...prevState.answers];
      newAnswers[action.questionId] = action.answerId;
      return { ...prevState, answers: newAnswers };
    }
    case 'SET_CORRECT_ANSWERS':
      return {
        ...prevState,
        correctAnswers: action.correctAnswers,
        correctChoices: action.correctChoices,
        revealedSpecies: action.revealedSpecies,
        xp: action.xp !== undefined ? action.xp : prevState.xp,
        achievements:
          action.achievements !== undefined ? action.achievements : prevState.achievements,
        notifications:
          action.notifications !== undefined ? action.notifications : prevState.notifications,
      };
    case 'CLEAR':
      return {
        ...prevState,
        quiz: null,
        answers: [],
        correctAnswers: [],
        correctChoices: [],
        revealedSpecies: [],
        xp: null,
        achievements: null,
        notifications: [],
        isLoading: false,
        error: null,
        emptyReason: null,
      };
    default:
      return prevState;
  }
};

const initialState: QuizState = {
  quiz: null,
  answers: [],
  correctAnswers: [],
  correctChoices: [],
  revealedSpecies: [],
  xp: null,
  achievements: null,
  notifications: [],
  stats: null,
  isLoadingStats: false,
  isLoading: false,
  error: null,
  emptyReason: null,
};

export function QuizProvider({ children }: { children: ReactNode }) {
  const [quizState, dispatch] = useReducer(quizReducer, initialState);
  const fetchSeqRef = useRef(0);

  const quizMethods = useMemo<QuizMethods>(
    () => ({
      fetchQuiz: async (options?: QuizCreateOptions): Promise<Quiz | null> => {
        const requestSeq = ++fetchSeqRef.current;
        dispatch({ type: 'FETCH_START' });
        try {
          const response = options
            ? await api.post<Quiz>(endpoints.quiz.getOrCreate, {
                ...(options.mode ? { mode: options.mode } : {}),
                ...(options.species_type !== undefined
                  ? { species_type: options.species_type }
                  : {}),
                ...(options.force_new !== undefined
                  ? { force_new: options.force_new }
                  : {}),
              })
            : await api.get<Quiz>(endpoints.quiz.getOrCreate);

          if (requestSeq !== fetchSeqRef.current) return null;
          dispatch({ type: 'SET_QUIZ', quiz: response.data });
          return response.data;
        } catch (error) {
          if (requestSeq !== fetchSeqRef.current) return null;
          // Backend returns 400 when user has no observed species / eligible questions yet;
          // treat that as a clean empty state rather than a network/server error.
          if (axios.isAxiosError(error) && error.response?.status === 400) {
            dispatch({
              type: 'FETCH_EMPTY',
              reason: extractEmptyReason(error.response.data),
            });
            return null;
          }
          console.error('Failed to fetch quiz', error);
          dispatch({
            type: 'FETCH_ERROR',
            error: translate(getCurrentLanguage(), 'quiz.loadError'),
          });
          return null;
        }
      },
      fetchStats: async (): Promise<UniversityStats | null> => {
        dispatch({ type: 'STATS_START' });
        try {
          const response = await api.get<UniversityStats>(endpoints.quiz.stats);
          dispatch({ type: 'SET_STATS', stats: response.data });
          return response.data;
        } catch (error) {
          console.error('Failed to fetch university stats', error);
          dispatch({ type: 'STATS_DONE' });
          return null;
        }
      },
      selectQuestion: (questionId: number, answerId: number) => {
        dispatch({ type: 'SELECT_ANSWER', questionId, answerId });
      },
      answerQuiz: async (state: QuizState): Promise<(boolean | null)[] | null> => {
        if (!state.quiz) return null;
        try {
          const questions = state.quiz.multiple_choice_questions;
          const multiplechoiceuseranswer_set = questions
            .map((q, i) => ({
              quiz: state.quiz!.id,
              question: q.id,
              user_answer: state.answers[i],
            }))
            .filter((a) => a.user_answer !== null);

          const response = await api.patch(endpoints.quiz.update(state.quiz.id), {
            multiplechoiceuseranswer_set,
          });

          const rawAnswers: RawUserAnswer[] =
            response.data.multiplechoiceuseranswer_set || [];
          const mapped = mapAnswersByQuestionId(questions, rawAnswers);

          const xpData =
            response.data.xp && typeof response.data.xp.total === 'number'
              ? response.data.xp
              : null;
          const achievementsData = response.data.achievements || null;
          const notificationsData = response.data.notifications || [];
          dispatch({
            type: 'SET_CORRECT_ANSWERS',
            correctAnswers: mapped.correctAnswers,
            correctChoices: mapped.correctChoices,
            revealedSpecies: mapped.revealedSpecies,
            xp: xpData,
            achievements: achievementsData,
            notifications: notificationsData,
          });
          return mapped.correctAnswers;
        } catch (error) {
          console.error('Failed to submit quiz', error);
          return null;
        }
      },
      isQuestionSelected: (state: QuizState, questionId: number, answerId: number) => {
        return state.answers[questionId] === answerId;
      },
      isQuestionAnswered: (state: QuizState, questionId: number) => {
        return typeof state.correctAnswers?.[questionId] === 'boolean';
      },
      isAnswerCorrect: (state: QuizState, questionId: number) => {
        return state.correctAnswers?.[questionId] === true;
      },
      clearQuiz: () => {
        fetchSeqRef.current += 1;
        dispatch({ type: 'CLEAR' });
      },
    }),
    []
  );

  const value = useMemo(
    () => ({ quizState, quizMethods }),
    [quizState, quizMethods]
  );

  return (
    <QuizContext.Provider value={value}>
      {children}
    </QuizContext.Provider>
  );
}

export function useQuiz() {
  const context = useContext(QuizContext);
  if (!context) {
    throw new Error('useQuiz must be used within a QuizProvider');
  }
  return context;
}
