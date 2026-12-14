'use client';

import React, { createContext, useContext, useReducer, useMemo, ReactNode } from 'react';
import axios from 'axios';
import { api, endpoints } from '@/lib/api';
import { GameNotification } from '@/contexts/NotificationContext';
import { Achievements } from '@/lib/AchievementModal';

interface Question {
  id: number;
  species: number;
  species_name: string;
  question: string;
  choices: string[];
  correct_answer?: number;
}

interface RawUserAnswer {
  question: number;
  user_answer?: number;
  is_correct?: boolean | null;
  correct_choice?: number | null;
}

interface Quiz {
  id: number;
  multiple_choice_questions: Question[];
  multiplechoiceuseranswer_set?: RawUserAnswer[];
  xp?: QuizXp | null;
}

interface QuizXp {
  total: number;
  breakdown: any[];
}

interface QuizState {
  quiz: Quiz | null;
  answers: (number | null)[];
  correctAnswers: (boolean | null)[];
  correctChoices: (number | null)[];
  xp: QuizXp | null;
  achievements: Achievements | null;
  notifications: GameNotification[];
  isLoading: boolean;
  error: string | null;
}

interface QuizMethods {
  fetchQuiz: () => Promise<void>;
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
  | { type: 'SET_QUIZ'; quiz: Quiz }
  | { type: 'SELECT_ANSWER'; questionId: number; answerId: number }
  | {
      type: 'SET_CORRECT_ANSWERS';
      correctAnswers: (boolean | null)[];
      correctChoices: (number | null)[];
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
  };
}

const quizReducer = (prevState: QuizState, action: QuizAction): QuizState => {
  switch (action.type) {
    case 'FETCH_START':
      return {
        ...prevState,
        isLoading: true,
        error: null,
      };
    case 'FETCH_ERROR':
      return {
        ...prevState,
        isLoading: false,
        error: action.error,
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
        quiz: action.quiz,
        answers: mapped.answers,
        correctAnswers: mapped.correctAnswers,
        correctChoices: mapped.correctChoices,
        xp: xpData,
        achievements: null,
        notifications: [],
        isLoading: false,
        error: null,
      };
    }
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
        xp: action.xp !== undefined ? action.xp : prevState.xp,
        achievements:
          action.achievements !== undefined ? action.achievements : prevState.achievements,
        notifications:
          action.notifications !== undefined ? action.notifications : prevState.notifications,
      };
    case 'CLEAR':
      return {
        quiz: null,
        answers: [],
        correctAnswers: [],
        correctChoices: [],
        xp: null,
        achievements: null,
        notifications: [],
        isLoading: false,
        error: null,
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
  xp: null,
  achievements: null,
  notifications: [],
  isLoading: false,
  error: null,
};

export function QuizProvider({ children }: { children: ReactNode }) {
  const [quizState, dispatch] = useReducer(quizReducer, initialState);

  const quizMethods = useMemo<QuizMethods>(
    () => ({
      fetchQuiz: async () => {
        dispatch({ type: 'FETCH_START' });
        try {
          const response = await api.get(endpoints.quiz.random);
          dispatch({ type: 'SET_QUIZ', quiz: response.data });
        } catch (error) {
          // Backend returns 400 when user has no observed species with quiz questions yet;
          // treat that as a clean empty state rather than a network/server error.
          if (axios.isAxiosError(error) && error.response?.status === 400) {
            dispatch({ type: 'CLEAR' });
            return;
          }
          console.error('Failed to fetch quiz', error);
          dispatch({
            type: 'FETCH_ERROR',
            error: 'Could not load examination papers. Please check your connection and try again.',
          });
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
