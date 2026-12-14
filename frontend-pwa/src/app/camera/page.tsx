'use client';

import { useRef, useState, useEffect, useCallback, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useLocation } from '@/contexts/LocationContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { extractExifData } from '@/lib/exif';
import { saveActiveDraft, SpecimenType } from '@/lib/specimenQueue';
import { ArrowLeftIcon } from '@/components/ui/ArchivalIcons';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import { SPRING_TACTILE } from '@/lib/motion';
import { useT } from '@/lib/i18n';

const MAX_IMAGE_DIM = 1600;

function parseTypeParam(raw: string | null): SpecimenType | null {
  if (raw === 'bird' || raw === 'plant' || raw === 'insect') {
    return raw;
  }
  return null;
}

function CameraPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { authState } = useAuth();
  const { observationMethods } = useObservation();
  const { locationState, requestLocation } = useLocation();
  const isOnline = useOnlineStatus();
  const { t } = useT();
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const mountedRef = useRef(true);
  const streamRequestIdRef = useRef(0);
  const [hasPermission, setHasPermission] = useState<boolean | null>(null);
  const [facingMode, setFacingMode] = useState<'user' | 'environment'>('environment');
  const [isVideoReady, setIsVideoReady] = useState(false);
  const [isProcessingGallery, setIsProcessingGallery] = useState(false);
  const [galleryError, setGalleryError] = useState<string | null>(null);

  const requestedType = parseTypeParam(searchParams.get('type'));
  const resolvedType: SpecimenType = requestedType ?? 'bird';

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsVideoReady(false);
  }, []);

  const startCamera = useCallback(
    async (mode: 'user' | 'environment') => {
      const reqId = ++streamRequestIdRef.current;
      stopCamera();

      if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
        if (mountedRef.current && reqId === streamRequestIdRef.current) {
          setHasPermission(false);
        }
        return;
      }

      try {
        const mediaStream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: mode },
          audio: false,
        });

        // Prevent stream leak if component unmounted or a newer camera switch superseded this request
        if (!mountedRef.current || reqId !== streamRequestIdRef.current) {
          mediaStream.getTracks().forEach((track) => track.stop());
          return;
        }

        streamRef.current = mediaStream;
        setHasPermission(true);
        if (videoRef.current) {
          videoRef.current.srcObject = mediaStream;
        }
      } catch (error) {
        console.error('Camera access denied:', error);
        if (mountedRef.current && reqId === streamRequestIdRef.current) {
          setHasPermission(false);
        }
      }
    },
    [stopCamera]
  );

  useEffect(() => {
    mountedRef.current = true;
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
      return;
    }
    observationMethods.clearObservation();
    if (requestedType) {
      observationMethods.setObservationTypeOrOrgan(requestedType);
    }
    requestLocation();
    startCamera('environment');

    return () => {
      mountedRef.current = false;
      streamRequestIdRef.current += 1;
      stopCamera();
    };
  }, [
    authState.isLoading,
    authState.userToken,
    requestedType,
    router,
    observationMethods,
    requestLocation,
    startCamera,
    stopCamera,
  ]);

  const capturePhoto = useCallback(async () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;
    if (video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) return;

    let width = video.videoWidth;
    let height = video.videoHeight;
    if (width > MAX_IMAGE_DIM || height > MAX_IMAGE_DIM) {
      const scale = MAX_IMAGE_DIM / Math.max(width, height);
      width = Math.round(width * scale);
      height = Math.round(height * scale);
    }

    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.drawImage(video, 0, 0, width, height);
    const base64 = canvas.toDataURL('image/jpeg', 0.8).split(',')[1];
    const datetime = new Date().toISOString();
    const capturedLocation = locationState.location
      ? {
          latitude: locationState.location.latitude,
          longitude: locationState.location.longitude,
        }
      : null;

    observationMethods.setObservationTypeOrOrgan(resolvedType);
    observationMethods.setObservationImage(base64);
    observationMethods.setObservationDatetime(datetime);

    if (capturedLocation) {
      observationMethods.setObservationLocation(capturedLocation);
    }

    await saveActiveDraft({
      imageBase64: base64,
      type: resolvedType,
      organ: resolvedType === 'plant' ? 'auto' : 'whole',
      datetime,
      location: capturedLocation,
    });

    router.push('/observation/confirm');
  }, [observationMethods, router, locationState.location, resolvedType]);

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const input = e.target;
    const file = input.files?.[0];
    // Reset input value so selecting the same file again still triggers onChange
    input.value = '';
    if (!file) return;

    setGalleryError(null);
    setIsProcessingGallery(true);

    let exifData: Awaited<ReturnType<typeof extractExifData>> = {};
    try {
      exifData = await extractExifData(file);
    } catch {
      // Non-fatal: continue without EXIF metadata
    }

    const reader = new FileReader();
    reader.onerror = () => {
      if (!mountedRef.current) return;
      setIsProcessingGallery(false);
      setGalleryError(t('camera.readError'));
    };
    reader.onload = () => {
      const dataUrl = reader.result as string;
      const img = new window.Image();
      img.onerror = () => {
        if (!mountedRef.current) return;
        setIsProcessingGallery(false);
        setGalleryError(t('camera.decodeError'));
      };
      img.onload = async () => {
        if (!mountedRef.current) return;
        try {
          let { width, height } = img;
          if (width > MAX_IMAGE_DIM || height > MAX_IMAGE_DIM) {
            const scale = MAX_IMAGE_DIM / Math.max(width, height);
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

          const datetime = exifData.datetime || new Date().toISOString();
          const capturedLocation = exifData.location ?? null;

          observationMethods.setObservationTypeOrOrgan(resolvedType);
          observationMethods.setObservationImage(base64);
          observationMethods.setObservationDatetime(datetime);
          if (capturedLocation) {
            observationMethods.setObservationLocation(capturedLocation);
          }

          await saveActiveDraft({
            imageBase64: base64,
            type: resolvedType,
            organ: resolvedType === 'plant' ? 'auto' : 'whole',
            datetime,
            location: capturedLocation,
          });

          if (!mountedRef.current) return;
          setIsProcessingGallery(false);
          router.push('/observation/confirm');
        } catch {
          if (!mountedRef.current) return;
          setIsProcessingGallery(false);
          setGalleryError(t('camera.processError'));
        }
      };
      img.src = dataUrl;
    };
    reader.readAsDataURL(file);
  };

  if (authState.isLoading || !authState.userToken) return null;

  return (
    <div className="relative min-h-screen bg-[#15110d] overflow-hidden">
      <button
        type="button"
        onClick={() => router.back()}
        aria-label={t('camera.goBack')}
        className="absolute left-4 z-20 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-ink/60 backdrop-blur-md border border-vellum/20 text-vellum-tint font-garamond text-base hover:bg-ink/80 transition-colors"
        style={{ top: 'max(env(safe-area-inset-top, 16px), 16px)' }}
      >
        <ArrowLeftIcon size={15} />
        <span>{t('common.back')}</span>
      </button>

      {!isOnline && (
        <div
          role="status"
          className="absolute right-4 z-20 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-ink/70 backdrop-blur-md border border-ochre-light/45 text-vellum-tint font-garamond text-xs tracking-wide"
          style={{ top: 'max(env(safe-area-inset-top, 16px), 16px)' }}
        >
          <span className="w-2 h-2 rounded-full bg-[#d49a3a]" aria-hidden="true" />
          <span>{t('camera.offlineSavesLater')}</span>
        </div>
      )}

      {galleryError && (
        <div
          role="alert"
          className="absolute left-4 right-4 z-30 max-w-sm mx-auto folio-card-solid rounded-lg px-4 py-3 flex items-center justify-between gap-3"
          style={{ top: 'max(calc(env(safe-area-inset-top, 16px) + 52px), 68px)' }}
        >
          <p className="font-garamond text-sm text-madder leading-snug">{galleryError}</p>
          <button
            type="button"
            onClick={() => setGalleryError(null)}
            className="text-xs font-garamond text-ink-muted hover:text-ink flex-shrink-0"
          >
            {t('common.dismiss')}
          </button>
        </div>
      )}

      {isProcessingGallery && (
        <div className="fixed inset-0 z-40 bg-ink/75 backdrop-blur-sm flex items-center justify-center p-6">
          <div className="folio-card-solid rounded-xl px-8 py-7">
            <LoadingSpinner size="lg" label={t('camera.preparingPhoto')} />
          </div>
        </div>
      )}

      {hasPermission === false ? (
        <div className="flex flex-col items-center justify-center min-h-screen px-6">
          <div className="folio-card-solid rounded-xl max-w-sm w-full p-7 text-center">
            <h1 className="font-old-standard text-2xl text-ink mb-2">
              {t('camera.unavailableTitle')}
            </h1>
            <p className="font-garamond text-base text-ink-soft mb-6 leading-relaxed">
              {t('camera.unavailableDescription')}
            </p>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isProcessingGallery}
              className="btn-primary text-lg py-2.5 w-full"
            >
              {t('camera.uploadGallery')}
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
            onLoadedMetadata={() => {
              if (videoRef.current && videoRef.current.videoWidth > 0) {
                setIsVideoReady(true);
              }
            }}
            onCanPlay={() => {
              if (videoRef.current && videoRef.current.videoWidth > 0) {
                setIsVideoReady(true);
              }
            }}
            className={`w-full h-screen object-cover ${facingMode === 'user' ? '-scale-x-100' : ''}`}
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
              type="button"
              whileTap={{ scale: 0.92 }}
              transition={SPRING_TACTILE}
              onClick={() => fileInputRef.current?.click()}
              disabled={isProcessingGallery}
              className="w-12 h-12 rounded-full bg-ink/55 backdrop-blur-md border border-vellum/25 text-vellum-tint flex items-center justify-center hover:bg-ink/75 transition-colors disabled:opacity-50"
              title={t('camera.galleryTitle')}
              aria-label={t('camera.galleryAria')}
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.7} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </motion.button>

            <motion.button
              type="button"
              whileHover={isVideoReady ? { scale: 1.04 } : undefined}
              whileTap={isVideoReady ? { scale: 0.9 } : undefined}
              transition={SPRING_TACTILE}
              onClick={capturePhoto}
              disabled={!isVideoReady || isProcessingGallery}
              className="w-[76px] h-[76px] rounded-full p-1.5 border-[3px] border-vellum-tint/95 bg-ink/30 backdrop-blur-sm shadow-folio-lg disabled:opacity-45"
              title={t('camera.takePhoto')}
              aria-label={t('camera.takePhoto')}
            >
              <span className="block w-full h-full rounded-full bg-vellum-tint/95" />
            </motion.button>

            <motion.button
              type="button"
              whileTap={{ scale: 0.92, rotate: 90 }}
              transition={SPRING_TACTILE}
              onClick={() => {
                const nextMode = facingMode === 'user' ? 'environment' : 'user';
                setFacingMode(nextMode);
                startCamera(nextMode);
              }}
              disabled={isProcessingGallery}
              className="w-12 h-12 rounded-full bg-ink/55 backdrop-blur-md border border-vellum/25 text-vellum-tint flex items-center justify-center hover:bg-ink/75 transition-colors disabled:opacity-50"
              title={t('camera.switchCamera')}
              aria-label={t('camera.switchCamera')}
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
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

export default function CameraPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#15110d]" />}>
      <CameraPageContent />
    </Suspense>
  );
}
