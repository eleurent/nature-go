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

export default function SignInPage() {
  const router = useRouter();
  const { authState, authMethods } = useAuth();
  const { t } = useT();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    authMethods.clearError();
  }, [authMethods]);

  useEffect(() => {
    if (authState.userToken) {
      router.replace('/home');
    }
  }, [authState.userToken, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    await authMethods.signIn({ username, password });
    setIsLoading(false);
  };

  if (authState.userToken) {
    return null;
  }

  return (
    <div className="page-background min-h-screen flex flex-col">
      <TopBar onBack={() => router.push('/')} backLabel={t('common.home')} />

      <div className="flex-1 flex flex-col items-center justify-center px-5 pb-12 pt-4">
        <motion.div
          variants={folioContainer}
          initial="hidden"
          animate="visible"
          className="w-full max-w-sm folio-double-frame px-7 py-9"
        >
          <motion.div variants={folioItem} className="text-center mb-7">
            <h1 className="text-3xl font-old-standard tracking-wide text-ink">
              {t('auth.signInTitle')}
            </h1>
            <RuleDivider className="mt-3" width="sm" />
          </motion.div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <motion.div variants={folioItem}>
              <label htmlFor="username" className="block font-garamond text-base text-ink-soft mb-1">
                {t('auth.username')}
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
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
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="input-field"
                autoComplete="current-password"
                required
              />
            </motion.div>

            {authState.signInErrorMessage && (
              <motion.p
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                className="text-madder bg-madder-soft/80 border border-madder/25 rounded-[3px] px-3 py-2 font-garamond text-sm"
              >
                {authState.signInErrorMessage}
              </motion.p>
            )}

            <motion.button
              variants={folioItem}
              type="submit"
              className="btn-primary text-lg py-3 mt-2 w-full"
              disabled={isLoading}
            >
              {isLoading ? t('auth.signingIn') : t('landing.signIn')}
            </motion.button>
          </form>

          <motion.p variants={folioItem} className="text-center mt-6 font-garamond text-base text-ink-soft">
            {t('auth.newHere')}{' '}
            <Link href="/signup" className="text-oxblood font-medium underline underline-offset-4 hover:text-oxblood-dark">
              {t('auth.createAnAccount')}
            </Link>
          </motion.p>
        </motion.div>
      </div>
    </div>
  );
}
