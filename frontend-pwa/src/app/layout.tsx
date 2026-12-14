import type { Metadata, Viewport } from 'next';
import './globals.css';
import { SettingsProvider } from '@/contexts/SettingsContext';
import { AuthProvider } from '@/contexts/AuthContext';
import { UserProfileProvider } from '@/contexts/UserProfileContext';
import { ObservationProvider } from '@/contexts/ObservationContext';
import { QuizProvider } from '@/contexts/QuizContext';
import { LocationProvider } from '@/contexts/LocationContext';
import { NotificationProvider } from '@/contexts/NotificationContext';
import NotificationToast from '@/components/NotificationToast';
import { MotionProvider } from '@/lib/motion';

export const metadata: Metadata = {
  title: 'Nature GO',
  description: 'A wildlife identification game — become a naturalist',
  manifest: '/manifest.json',
  referrer: 'strict-origin-when-cross-origin',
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
    <html lang="en">
      <head>
        <link rel="apple-touch-icon" href="/icons/icon-192.png" />
      </head>
      <body>
        <MotionProvider>
          <SettingsProvider>
            <AuthProvider>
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
            </AuthProvider>
          </SettingsProvider>
        </MotionProvider>
      </body>
    </html>
  );
}
