import axios from 'axios';
import { storage } from './storage';
import { getCurrentLanguage, Language, setCurrentLanguage } from './i18nCore';

const isLocalHostname = (hostname: string): boolean => {
  if (
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '::1' ||
    hostname === '[::1]' ||
    hostname.endsWith('.local')
  ) {
    return true;
  }
  return (
    /^192\.168\.\d{1,3}\.\d{1,3}$/.test(hostname) ||
    /^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(hostname) ||
    /^172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}$/.test(hostname)
  );
};

const normalizeTrailingSlash = (url: string): string =>
  url.endsWith('/') ? url : `${url}/`;

const getApiUrl = (): string => {
  const envUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (typeof window !== 'undefined') {
    if (isLocalHostname(window.location.hostname) && envUrl) {
      return normalizeTrailingSlash(envUrl);
    }
    return normalizeTrailingSlash(window.location.origin);
  }
  return normalizeTrailingSlash(envUrl || 'http://localhost:8000/');
};

export const API_URL = getApiUrl();

export const api = axios.create({
  baseURL: API_URL,
  timeout: 30000,
});

let onUnauthorizedCallback: (() => void) | null = null;

export const setOnUnauthorized = (cb: (() => void) | null) => {
  onUnauthorizedCallback = cb;
};

export const setApiLanguage = (lang: Language) => {
  setCurrentLanguage(lang);
  api.defaults.headers.common['Accept-Language'] = lang;
};

api.interceptors.request.use((config) => {
  const lang = getCurrentLanguage();
  if (config.headers) {
    if (typeof (config.headers as { set?: unknown }).set === 'function') {
      (config.headers as { set: (k: string, v: string) => void }).set('Accept-Language', lang);
    } else {
      (config.headers as Record<string, string>)['Accept-Language'] = lang;
    }
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && typeof window !== 'undefined') {
      storage.remove('userToken');
      delete api.defaults.headers.common.Authorization;
      onUnauthorizedCallback?.();
    }
    return Promise.reject(error);
  }
);

export const setAuthToken = (token: string | null) => {
  if (token) {
    api.defaults.headers.common.Authorization = `Token ${token}`;
  } else {
    delete api.defaults.headers.common.Authorization;
  }
};

export const endpoints = {
  auth: {
    login: 'api/auth/login/',
    logout: 'api/auth/logout/',
    register: 'api/auth/register/',
  },
  profile: {
    get: 'api/profile/',
    update: 'api/profile/',
  },
  species: {
    list: (type: string) => `api/species/${type}/`,
    search: 'api/species/search/',
    detail: (id: number) => `api/species/${id}/`,
    observations: (id: number) => `api/species/${id}/observations/`,
    generateDescriptions: (id: number) =>
      `api/species/${id}/generate_descriptions/`,
    generateIllustration: (id: number) =>
      `api/species/${id}/generate_illustration/`,
    generateUserIllustration: (id: number) =>
      `api/species/${id}/generate_user_illustration/`,
    generateAudioDescription: (id: number) =>
      `api/species/${id}/generate_audio_description/`,
  },
  observations: {
    all: 'api/species/observation/',
    create: 'api/species/observation/',
    update: (id: number) => `api/species/observation/${id}/`,
    correct: (id: number) => `api/species/observation/${id}/correct/`,
    delete: (id: number) => `api/species/observation/${id}/delete/`,
  },
  quiz: {
    random: 'api/university/quiz/get_or_create/',
    getOrCreate: 'api/university/quiz/get_or_create/',
    stats: 'api/university/stats/',
    update: (id: number) => `api/university/quiz/${id}/`,
    generateQuestions: (id: number) =>
      `api/university/quiz/questions/generate/${id}/`,
  },
  poster: {
    list: 'api/poster/',
    regions: 'api/poster/regions/',
    data: (posterId: string) => `api/poster/${posterId}/`,
  },
  notifications: {
    list: 'api/notifications/',
    unreadCount: 'api/notifications/unread_count/',
    markRead: 'api/notifications/mark_read/',
    markSingleRead: (id: number) => `api/notifications/${id}/read/`,
    delete: (id: number) => `api/notifications/${id}/`,
  },
};
