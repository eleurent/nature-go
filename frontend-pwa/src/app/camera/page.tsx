'use client';

import { useRef, useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useLocation } from '@/contexts/LocationContext';
import { extractExifData } from '@/lib/exif';
import { ArrowLeftIcon } from '@/components/ui/ArchivalIcons';
import { SPRING_TACTILE } from '@/lib/motion';

export default function CameraPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationMethods } = useObservation();
  const { locationState } = useLocation();
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [hasPermission, setHasPermission] = useState<boolean | null>(null);
  const [facingMode, setFacingMode] = useState<'user' | 'environment'>('environment');

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }, []);

  const startCamera = useCallback(
    async (mode: 'user' | 'environment') => {
      stopCamera();
      try {
        const mediaStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: mode },
          audio: false,
        });
        streamRef.current = mediaStream;
        setHasPermission(true);
        if (videoRef.current) {
          videoRef.current.srcObject = mediaStream;
        }
      } catch (error) {
        console.error('Camera access denied:', error);
        setHasPermission(false);
      }
    },
    [stopCamera]
  );

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    observationMethods.clearObservation();
    startCamera('environment');

    return () => {
      stopCamera();
    };
  }, [authState.isLoading, authState.userToken, router, observationMethods, startCamera, stopCamera]);

  const capturePhoto = useCallback(async () => {
    if (!videoRef.current || !canvasRef.current) return;

    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.drawImage(video, 0, 0);
    const base64 = canvas.toDataURL('image/jpeg', 0.7).split(',')[1];

    observationMethods.setObservationImage(base64);
    observationMethods.setObservationDatetime(new Date().toISOString());

    if (locationState.location) {
      observationMethods.setObservationLocation({
        latitude: locationState.location.latitude,
        longitude: locationState.location.longitude,
      });
    }

    router.push('/observation/confirm');
  }, [observationMethods, router, locationState]);

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const exifData = await extractExifData(file);

    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = reader.result as string;
      const img = new window.Image();
      img.onload = () => {
        const maxDim = 1600;
        let { width, height } = img;
        if (width > maxDim || height > maxDim) {
          const scale = maxDim / Math.max(width, height);
          width = Math.round(width * scale);
          height = Math.round(height * scale);
        }
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        let base64 = dataUrl.split(',')[1];
        if (ctx) {
          ctx.drawImage(img, 0, 0, width, height);
          base64 = canvas.toDataURL('image/jpeg', 0.8).split(',')[1];
        }

        observationMethods.setObservationImage(base64);
        if (exifData.datetime) {
          observationMethods.setObservationDatetime(exifData.datetime);
        } else {
          observationMethods.setObservationDatetime(new Date().toISOString());
        }
        if (exifData.location) {
          observationMethods.setObservationLocation(exifData.location);
        }
        router.push('/observation/confirm');
      };
      img.src = dataUrl;
    };
    reader.readAsDataURL(file);
  };

  if (authState.isLoading || !authState.userToken) return null;

  return (
    <div className="relative min-h-screen bg-[#15110d] overflow-hidden">
      <button
        onClick={() => router.back()}
        aria-label="Go back"
        className="absolute left-4 z-20 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-ink/60 backdrop-blur-md border border-vellum/20 text-vellum-tint font-garamond text-base hover:bg-ink/80 transition-colors"
        style={{ top: 'max(env(safe-area-inset-top, 16px), 16px)' }}
      >
        <ArrowLeftIcon size={15} />
        <span>Back</span>
      </button>

      {hasPermission === false ? (
        <div className="flex flex-col items-center justify-center min-h-screen px-6">
          <div className="folio-card-solid rounded-xl max-w-sm w-full p-7 text-center">
            <h1 className="font-old-standard text-2xl text-ink mb-2">
              Camera unavailable
            </h1>
            <p className="font-garamond text-base text-ink-soft mb-6 leading-relaxed">
              Enable camera access in your browser settings, or pick an existing photo from your library.
            </p>
            <button
              onClick={() => fileInputRef.current?.click()}
              className="btn-primary text-lg py-2.5 w-full"
            >
              Upload from gallery
            </button>
          </div>
        </div>
      ) : (
        <>
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="w-full h-screen object-cover"
          />
          <canvas ref={canvasRef} className="hidden" />

          {/* Subtle optical viewfinder corner guides */}
          <div className="pointer-events-none fixed inset-x-8 top-24 bottom-36 z-10">
            <div className="absolute top-0 left-0 w-6 h-6 border-t-2 border-l-2 border-vellum/55 rounded-tl-sm" />
            <div className="absolute top-0 right-0 w-6 h-6 border-t-2 border-r-2 border-vellum/55 rounded-tr-sm" />
            <div className="absolute bottom-0 left-0 w-6 h-6 border-b-2 border-l-2 border-vellum/55 rounded-bl-sm" />
            <div className="absolute bottom-0 right-0 w-6 h-6 border-b-2 border-r-2 border-vellum/55 rounded-br-sm" />
          </div>

          <div
            className="absolute bottom-0 left-0 right-0 z-20 flex items-center justify-center gap-10 pt-10 bg-gradient-to-t from-ink/85 via-ink/40 to-transparent"
            style={{ paddingBottom: 'max(env(safe-area-inset-bottom, 32px), 32px)' }}
          >
            <motion.button
              whileTap={{ scale: 0.92 }}
              transition={SPRING_TACTILE}
              onClick={() => fileInputRef.current?.click()}
              className="w-12 h-12 rounded-full bg-ink/55 backdrop-blur-md border border-vellum/25 text-vellum-tint flex items-center justify-center hover:bg-ink/75 transition-colors"
              title="Gallery"
              aria-label="Choose photo from gallery"
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </motion.button>

            <motion.button
              whileHover={{ scale: 1.04 }}
              whileTap={{ scale: 0.9 }}
              transition={SPRING_TACTILE}
              onClick={capturePhoto}
              className="w-[76px] h-[76px] rounded-full p-1.5 border-[3px] border-vellum-tint/95 bg-ink/30 backdrop-blur-sm shadow-folio-lg"
              title="Take photo"
              aria-label="Take photo"
            >
              <span className="block w-full h-full rounded-full bg-vellum-tint/95" />
            </motion.button>

            <motion.button
              whileTap={{ scale: 0.92, rotate: 90 }}
              transition={SPRING_TACTILE}
              onClick={() => {
                const nextMode = facingMode === 'user' ? 'environment' : 'user';
                setFacingMode(nextMode);
                startCamera(nextMode);
              }}
              className="w-12 h-12 rounded-full bg-ink/55 backdrop-blur-md border border-vellum/25 text-vellum-tint flex items-center justify-center hover:bg-ink/75 transition-colors"
              title="Switch camera"
              aria-label="Switch camera"
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
            </motion.button>
          </div>
        </>
      )}

      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        onChange={handleFileSelect}
        className="hidden"
      />
    </div>
  );
}
