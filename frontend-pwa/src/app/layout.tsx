import type { Metadata, Viewport } from 'next';
import { EB_Garamond, Old_Standard_TT, Special_Elite } from 'next/font/google';
import './globals.css';
import { SettingsProvider } from '@/contexts/SettingsContext';
import { AuthProvider } from '@/contexts/AuthContext';
import { SpecimenQueueProvider } from '@/contexts/SpecimenQueueContext';
import { UserProfileProvider } from '@/contexts/UserProfileContext';
import { ObservationProvider } from '@/contexts/ObservationContext';
import { QuizProvider } from '@/contexts/QuizContext';
import { LocationProvider } from '@/contexts/LocationContext';
import { NotificationProvider } from '@/contexts/NotificationContext';
import NotificationToast from '@/components/NotificationToast';
import { MotionProvider } from '@/lib/motion';

const ebGaramond = EB_Garamond({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
  style: ['normal', 'italic'],
  variable: '--font-garamond',
  display: 'swap',
});

const oldStandard = Old_Standard_TT({
  subsets: ['latin'],
  weight: ['400', '700'],
  style: ['normal', 'italic'],
  variable: '--font-old-standard',
  display: 'swap',
});

const specialElite = Special_Elite({
  subsets: ['latin'],
  weight: '400',
  variable: '--font-special-elite',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'Nature GO',
  description: 'A wildlife identification game — become a naturalist',
  manifest: '/manifest.json',
  referrer: 'strict-origin-when-cross-origin',
  icons: {
    icon: [
      { url: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
      { url: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
    ],
    apple: [
      { url: '/icons/apple-touch-icon.png', sizes: '180x180', type: 'image/png' },
    ],
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: 'default',
    title: 'Nature GO',
  },
};

export const viewport: Viewport = {
  themeColor: '#7a1f1f',
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${ebGaramond.variable} ${oldStandard.variable} ${specialElite.variable}`}
    >
      <body>
        <MotionProvider>
          <SettingsProvider>
            <AuthProvider>
              <SpecimenQueueProvider>
                <NotificationProvider>
                  <LocationProvider>
                    <UserProfileProvider>
                      <ObservationProvider>
                        <QuizProvider>
                          <NotificationToast />
                          {children}
                        </QuizProvider>
                      </ObservationProvider>
                    </UserProfileProvider>
                  </LocationProvider>
                </NotificationProvider>
              </SpecimenQueueProvider>
            </AuthProvider>
          </SettingsProvider>
        </MotionProvider>
      </body>
    </html>
  );
}
