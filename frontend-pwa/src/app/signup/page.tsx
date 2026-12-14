'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import { folioContainer, folioItem } from '@/lib/motion';
import { useT } from '@/lib/i18n';

export default function SignUpPage() {
  const router = useRouter();
  const { authState, authMethods } = useAuth();
  const { t } = useT();
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    confirmPassword: '',
    first_name: '',
    last_name: '',
  });
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    authMethods.clearError();
  }, [authMethods]);

  useEffect(() => {
    if (authState.userToken) {
      router.replace('/character');
    }
  }, [authState.userToken, router]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (formData.password !== formData.confirmPassword) {
      setError(t('auth.passwordsMismatch'));
      return;
    }

    if (formData.password.length < 6) {
      setError(t('auth.passwordTooShort'));
      return;
    }

    setIsLoading(true);
    await authMethods.signUp({
      username: formData.username,
      password: formData.password,
      first_name: formData.first_name,
      last_name: formData.last_name,
    });
    setIsLoading(false);
  };

  if (authState.userToken) {
    return null;
  }

  return (
    <div className="page-background min-h-screen flex flex-col">
      <TopBar onBack={() => router.push('/')} backLabel={t('common.home')} />

      <div className="flex-1 flex flex-col items-center justify-center px-5 py-6 pb-12">
        <motion.div
          variants={folioContainer}
          initial="hidden"
          animate="visible"
          className="w-full max-w-sm folio-double-frame px-7 py-8"
        >
          <motion.div variants={folioItem} className="text-center mb-6">
            <h1 className="text-3xl font-old-standard tracking-wide text-ink">
              {t('auth.createAccountTitle')}
            </h1>
            <RuleDivider className="mt-3" width="sm" />
          </motion.div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-3.5">
            <motion.div variants={folioItem} className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="first_name" className="block font-garamond text-base text-ink-soft mb-1">
                  {t('auth.firstName')}
                </label>
                <input
                  id="first_name"
                  name="first_name"
                  type="text"
                  value={formData.first_name}
                  onChange={handleChange}
                  className="input-field"
                  required
                />
              </div>
              <div>
                <label htmlFor="last_name" className="block font-garamond text-base text-ink-soft mb-1">
                  {t('auth.lastName')}
                </label>
                <input
                  id="last_name"
                  name="last_name"
                  type="text"
                  value={formData.last_name}
                  onChange={handleChange}
                  className="input-field"
                  required
                />
              </div>
            </motion.div>

            <motion.div variants={folioItem}>
              <label htmlFor="username" className="block font-garamond text-base text-ink-soft mb-1">
                {t('auth.username')}
              </label>
              <input
                id="username"
                name="username"
                type="text"
                value={formData.username}
                onChange={handleChange}
                className="input-field"
                autoCapitalize="none"
                autoCorrect="off"
                autoComplete="username"
                required
              />
            </motion.div>

            <motion.div variants={folioItem}>
              <label htmlFor="password" className="block font-garamond text-base text-ink-soft mb-1">
                {t('auth.password')}
              </label>
              <input
                id="password"
                name="password"
                type="password"
                value={formData.password}
                onChange={handleChange}
                className="input-field"
                autoComplete="new-password"
                required
              />
            </motion.div>

            <motion.div variants={folioItem}>
              <label htmlFor="confirmPassword" className="block font-garamond text-base text-ink-soft mb-1">
                {t('auth.confirmPassword')}
              </label>
              <input
                id="confirmPassword"
                name="confirmPassword"
                type="password"
                value={formData.confirmPassword}
                onChange={handleChange}
                className="input-field"
                autoComplete="new-password"
                required
              />
            </motion.div>

            {(error || authState.signInErrorMessage) && (
              <motion.p
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                className="text-madder bg-madder-soft/80 border border-madder/25 rounded-[3px] px-3 py-2 font-garamond text-sm"
              >
                {error || authState.signInErrorMessage}
              </motion.p>
            )}

            <motion.button
              variants={folioItem}
              type="submit"
              className="btn-primary text-lg py-3 mt-2 w-full"
              disabled={isLoading}
            >
              {isLoading ? t('auth.creatingAccount') : t('landing.createAccount')}
            </motion.button>
          </form>

          <motion.p variants={folioItem} className="text-center mt-6 font-garamond text-base text-ink-soft">
            {t('auth.alreadyHaveAccount')}{' '}
            <Link href="/signin" className="text-oxblood font-medium underline underline-offset-4 hover:text-oxblood-dark">
              {t('landing.signIn')}
            </Link>
          </motion.p>
        </motion.div>
      </div>
    </div>
  );
}
