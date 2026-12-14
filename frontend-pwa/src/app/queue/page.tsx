'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { useAuth } from '@/contexts/AuthContext';
import { useObservation } from '@/contexts/ObservationContext';
import { useSpecimenQueue } from '@/contexts/SpecimenQueueContext';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { extractExifData } from '@/lib/exif';
import { formatCoordinates } from '@/lib/map';
import {
  blobToBase64,
  downscaleImageFile,
  MAX_QUEUED_SPECIMENS,
  QueueFullError,
  QueuedSpecimen,
} from '@/lib/specimenQueue';
import TopBar from '@/components/ui/TopBar';
import RuleDivider from '@/components/ui/RuleDivider';
import LoadingSpinner from '@/components/ui/LoadingSpinner';
import {
  BirdIcon,
  FlowerIcon,
  InsectIcon,
  LeafIcon,
  MapPinIcon,
} from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, folioContainer, folioItem } from '@/lib/motion';

function formatArchivalDate(isoString: string): string {
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return 'Undated specimen';
  const archivalYear = parsed.getFullYear() - 200;
  const month = parsed.toLocaleString('en-GB', { month: 'short' });
  const day = parsed.getDate();
  const hours = String(parsed.getHours()).padStart(2, '0');
  const minutes = String(parsed.getMinutes()).padStart(2, '0');
  return `${day} ${month} ${archivalYear} · ${hours}:${minutes}`;
}

function formatDisciplineLabel(item: QueuedSpecimen): string {
  if (item.type === 'bird') return 'Bird';
  if (item.type === 'insect') return 'Insect / Spider';
  if (item.organ && item.organ !== 'whole') {
    const organLabel = item.organ.charAt(0).toUpperCase() + item.organ.slice(1);
    return `Plant · ${organLabel}`;
  }
  return 'Plant';
}

function DisciplineIcon({ item }: { item: QueuedSpecimen }) {
  if (item.type === 'bird') return <BirdIcon size={14} />;
  if (item.type === 'insect') return <InsectIcon size={14} />;
  if (item.organ === 'flower') return <FlowerIcon size={14} />;
  return <LeafIcon size={14} />;
}

function SpecimenThumbnail({ blob, alt }: { blob: Blob; alt: string }) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    const objectUrl = URL.createObjectURL(blob);
    setUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [blob]);

  if (!url) {
    return (
      <div className="w-20 h-20 rounded-lg bg-vellum-deep border border-ink/15 flex-shrink-0" />
    );
  }

  return (
    <div className="w-20 h-20 rounded-lg overflow-hidden border border-ink/20 bg-vellum-deep flex-shrink-0 shadow-sm">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={url} alt={alt} className="w-full h-full object-cover" />
    </div>
  );
}

function StatusBadge({ item }: { item: QueuedSpecimen }) {
  const hasLocation =
    item.location != null &&
    item.location.latitude != null &&
    item.location.longitude != null;

  if (item.status === 'ready') {
    const candidateCount = item.identificationResponse?.identification_response?.results?.length;
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-garamond font-medium bg-verdigris-soft text-verdigris border border-verdigris/30">
        <span className="w-1.5 h-1.5 rounded-full bg-verdigris" aria-hidden="true" />
        <span>
          {candidateCount && candidateCount > 0 ? `Ready (${candidateCount})` : 'Ready'}
        </span>
      </span>
    );
  }

  if (item.status === 'identifying') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-garamond font-medium bg-prussian-soft text-prussian border border-prussian/30">
        <span
          className="w-2.5 h-2.5 rounded-full border border-prussian border-t-transparent animate-spin"
          aria-hidden="true"
        />
        <span>Identifying...</span>
      </span>
    );
  }

  if (item.status === 'error') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-garamond font-medium bg-madder-soft text-madder border border-madder/30">
        <span>Retry needed</span>
      </span>
    );
  }

  if (!hasLocation) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-garamond font-medium bg-ochre-soft text-ochre border border-ochre/30">
        <span>Needs location</span>
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-garamond font-medium bg-vellum-deep/80 text-ink-soft border border-ink/20">
      <span>Pending</span>
    </span>
  );
}

export default function FieldSatchelPage() {
  const router = useRouter();
  const { authState } = useAuth();
  const { observationMethods } = useObservation();
  const {
    items,
    pendingCount,
    readyCount,
    isAvailable,
    isLoading,
    isIdentifyingAll,
    identifyingProgress,
    enqueueSpecimen,
    removeSpecimen,
    identifyAll,
  } = useSpecimenQueue();
  const isOnline = useOnlineStatus();

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [discardingId, setDiscardingId] = useState<string | null>(null);
  const [importProgress, setImportProgress] = useState<{
    current: number;
    total: number;
  } | null>(null);
  const [bannerMessage, setBannerMessage] = useState<{
    tone: 'info' | 'error';
    text: string;
  } | null>(null);

  useEffect(() => {
    if (authState.isLoading) return;
    if (!authState.userToken) {
      router.replace('/');
    }
  }, [authState.isLoading, authState.userToken, router]);

  if (authState.isLoading || !authState.userToken) return null;

  const identifiableItems = items.filter(
    (item) =>
      (item.status === 'pending' || item.status === 'error') &&
      item.location != null &&
      item.location.latitude != null &&
      item.location.longitude != null
  );

  const handleIdentifyAll = async () => {
    setBannerMessage(null);
    const summary = await identifyAll();
    const notes: string[] = [];
    if (summary.succeeded > 0) {
      notes.push(
        `Identified ${summary.succeeded} ${summary.succeeded === 1 ? 'specimen' : 'specimens'} — tap Review to select species.`
      );
    }
    if (summary.failed > 0) {
      notes.push(
        `${summary.failed} ${summary.failed === 1 ? 'specimen' : 'specimens'} failed to identify.`
      );
    }
    if (summary.skippedNoLocation > 0) {
      notes.push(
        `${summary.skippedNoLocation} ${summary.skippedNoLocation === 1 ? 'specimen needs' : 'specimens need'} a pinned location first.`
      );
    }
    if (summary.abortedOffline) {
      notes.push('Paused because the connection dropped.');
    }

    if (notes.length > 0) {
      setBannerMessage({
        tone: summary.failed > 0 || summary.abortedOffline ? 'error' : 'info',
        text: notes.join(' '),
      });
    }
  };

  const handleOpenSpecimen = async (item: QueuedSpecimen) => {
    const hasLocation =
      item.location != null &&
      item.location.latitude != null &&
      item.location.longitude != null;

    // Missing GPS: route to confirm page to pin location & adjust discipline
    if (!hasLocation && item.status !== 'ready') {
      router.push(`/observation/confirm?queueId=${encodeURIComponent(item.id)}`);
      return;
    }

    setOpeningId(item.id);
    setBannerMessage(null);

    try {
      const base64 = await blobToBase64(item.imageBlob);
      observationMethods.loadQueuedObservation({
        queueId: item.id,
        image: base64,
        datetime: item.datetime,
        location: item.location,
        type: item.type,
        organ:
          item.type === 'plant' && item.organ === 'whole' ? 'auto' : item.organ,
        data:
          item.status === 'ready' && item.identificationResponse
            ? item.identificationResponse
            : null,
      });
      router.push('/observation/select');
    } catch {
      setBannerMessage({
        tone: 'error',
        text: 'Could not read that stored specimen photograph.',
      });
      setOpeningId(null);
    }
  };

  const handleDiscard = async (item: QueuedSpecimen) => {
    if (discardingId) return;
    setDiscardingId(item.id);
    try {
      await removeSpecimen(item.id, { deleteServerObservation: true });
    } finally {
      setDiscardingId(null);
    }
  };

  const handleRollImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const input = e.target;
    const files = Array.from(input.files || []);
    input.value = '';
    if (files.length === 0) return;

    setBannerMessage(null);
    setImportProgress({ current: 0, total: files.length });

    let added = 0;
    let missingGps = 0;
    let failed = 0;
    let hitCap = false;

    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        setImportProgress({ current: i + 1, total: files.length });

        try {
          let exifData: Awaited<ReturnType<typeof extractExifData>> = {};
          try {
            exifData = await extractExifData(file);
          } catch {
            // Non-fatal: continue without EXIF
          }

          const { imageBlob, thumbnailBlob } = await downscaleImageFile(file);
          await enqueueSpecimen({
            imageBlob,
            thumbnailBlob,
            type: 'bird',
            organ: 'whole',
            datetime: exifData.datetime || new Date().toISOString(),
            location: exifData.location ?? null,
          });
          added += 1;
          if (!exifData.location) {
            missingGps += 1;
          }
        } catch (err) {
          if (err instanceof QueueFullError) {
            hitCap = true;
            break;
          }
          failed += 1;
        }
      }
    } finally {
      setImportProgress(null);
    }

    const parts: string[] = [];
    if (added > 0) {
      parts.push(
        `Added ${added} ${added === 1 ? 'photograph' : 'photographs'} to your Field Satchel.`
      );
    }
    if (missingGps > 0) {
      parts.push(
        `${missingGps} lacked EXIF coordinates — tap "Pin location" before identifying.`
      );
    }
    if (hitCap) {
      parts.push(`Satchel limit (${MAX_QUEUED_SPECIMENS} specimens) reached.`);
    }
    if (failed > 0) {
      parts.push(
        `${failed} ${failed === 1 ? 'file' : 'files'} could not be decoded.`
      );
    }

    if (parts.length > 0) {
      setBannerMessage({
        tone: hitCap || failed > 0 ? 'error' : 'info',
        text: parts.join(' '),
      });
    }
  };

  const isBusy = isIdentifyingAll || importProgress !== null;

  return (
    <div className="page-background min-h-screen pb-14">
      <TopBar
        onBack={() => router.push('/home')}
        title="Field Satchel"
      />

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.36, ease: EASE_FOLIO }}
        className="max-w-md mx-auto px-5 pt-2 space-y-5"
      >
        {/* Archival header & connectivity indicator */}
        <header className="text-center pt-1">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-vellum/75 border border-ink/20 text-xs font-garamond text-ink-soft mb-2.5">
            <span
              className={`w-2 h-2 rounded-full ${
                isOnline ? 'bg-verdigris' : 'bg-ochre'
              }`}
              aria-hidden="true"
            />
            <span>
              {isOnline
                ? 'Online — ready to identify'
                : 'Offline — specimens stored locally'}
            </span>
          </div>
          <h1 className="font-old-standard text-2xl tracking-[0.12em] uppercase text-ink">
            Field Satchel
          </h1>
          <p className="font-garamond italic text-sm text-ink-muted mt-1">
            {items.length === 0
              ? 'Collected specimens await identification here'
              : `${items.length} of ${MAX_QUEUED_SPECIMENS} specimens · ${readyCount} ready · ${pendingCount} pending`}
          </p>
          <RuleDivider className="mt-3" width="sm" />
        </header>

        {!isAvailable && (
          <div
            role="alert"
            className="folio-card rounded-xl p-5 text-center border-madder/35"
          >
            <p className="font-old-standard text-lg text-ink mb-1">
              Offline storage unavailable
            </p>
            <p className="font-garamond text-sm text-ink-soft leading-relaxed">
              IndexedDB is disabled in this browser session (such as private browsing). You can still photograph and identify specimens directly while online.
            </p>
          </div>
        )}

        {bannerMessage && (
          <div
            role="status"
            className={`folio-card rounded-xl px-4 py-3 flex items-start justify-between gap-3 ${
              bannerMessage.tone === 'error'
                ? 'border-madder/40'
                : 'border-verdigris/35'
            }`}
          >
            <p
              className={`font-garamond text-sm leading-snug ${
                bannerMessage.tone === 'error' ? 'text-madder' : 'text-ink-soft'
              }`}
            >
              {bannerMessage.text}
            </p>
            <button
              type="button"
              onClick={() => setBannerMessage(null)}
              className="text-xs font-garamond text-ink-muted hover:text-ink flex-shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Action toolbar */}
        {isAvailable && (
          <div className="flex flex-col gap-2.5">
            {identifiableItems.length > 0 && (
              <button
                type="button"
                onClick={handleIdentifyAll}
                disabled={!isOnline || isBusy}
                className="btn-primary text-base py-3 w-full"
              >
                {isIdentifyingAll && identifyingProgress
                  ? `Identifying ${identifyingProgress.current} of ${identifyingProgress.total}...`
                  : isOnline
                    ? `Identify All (${identifiableItems.length})`
                    : `Identify All (offline)`}
              </button>
            )}

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isBusy || items.length >= MAX_QUEUED_SPECIMENS}
              className="btn-secondary text-base py-2.5 w-full disabled:opacity-45"
            >
              {importProgress
                ? `Adding photo ${importProgress.current} of ${importProgress.total}...`
                : 'Add photos from roll'}
            </button>
          </div>
        )}

        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept="image/*"
          onChange={handleRollImport}
          className="hidden"
        />

        {/* Specimen list or empty state */}
        {isLoading ? (
          <div className="folio-card rounded-xl py-12 flex justify-center">
            <LoadingSpinner size="md" label="Opening satchel..." />
          </div>
        ) : items.length === 0 ? (
          <div className="folio-card rounded-xl p-7 text-center">
            <p className="font-old-standard text-xl text-ink mb-2">
              Your satchel is empty
            </p>
            <p className="font-garamond italic text-base text-ink-soft mb-6 leading-relaxed">
              Capture specimens in the field without signal, or add photographs from your camera roll to identify later.
            </p>
            <Link href="/camera" className="btn-primary text-base py-2.5 px-7">
              Open camera
            </Link>
          </div>
        ) : (
          <motion.div
            variants={folioContainer}
            initial="hidden"
            animate="visible"
            className="space-y-3.5"
          >
            {items.map((item) => {
              const hasLocation =
                item.location != null &&
                item.location.latitude != null &&
                item.location.longitude != null;
              const isReady =
                item.status === 'ready' && Boolean(item.identificationResponse);
              const isItemIdentifying = item.status === 'identifying';
              const isOpening = openingId === item.id;
              const isDiscarding = discardingId === item.id;

              return (
                <motion.article
                  key={item.id}
                  variants={folioItem}
                  className="folio-card rounded-xl p-3.5 space-y-3"
                >
                  <div className="flex gap-3.5 items-start">
                    <SpecimenThumbnail
                      blob={item.thumbnailBlob || item.imageBlob}
                      alt={`${formatDisciplineLabel(item)} specimen`}
                    />

                    <div className="flex-1 min-w-0 space-y-1.5">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-vellum/80 border border-ink/15 text-xs font-garamond font-medium text-ink">
                          <DisciplineIcon item={item} />
                          <span>{formatDisciplineLabel(item)}</span>
                        </span>
                        <StatusBadge item={item} />
                      </div>

                      <p className="text-xs font-garamond text-ink-muted tabular-nums">
                        {formatArchivalDate(item.datetime)}
                      </p>

                      {hasLocation ? (
                        <p className="inline-flex items-center gap-1 text-xs font-garamond text-ink-soft tabular-nums">
                          <MapPinIcon size={12} className="text-oxblood flex-shrink-0" />
                          <span>
                            {formatCoordinates(
                              item.location!.latitude,
                              item.location!.longitude
                            )}
                          </span>
                        </p>
                      ) : (
                        <Link
                          href={`/observation/confirm?queueId=${encodeURIComponent(item.id)}`}
                          className="inline-flex items-center gap-1 text-xs font-garamond font-medium text-ochre hover:text-oxblood underline underline-offset-2"
                        >
                          <MapPinIcon size={12} />
                          <span>Pin location</span>
                        </Link>
                      )}

                      {item.errorMessage && (
                        <p className="text-xs font-garamond italic text-madder leading-snug">
                          {item.errorMessage}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="pt-2 border-t border-ink/10 flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      {isReady ? (
                        <button
                          type="button"
                          onClick={() => handleOpenSpecimen(item)}
                          disabled={isOpening || isDiscarding}
                          className="px-3.5 py-1.5 rounded-[3px] bg-verdigris hover:bg-verdigris-dark text-vellum-tint font-garamond text-sm font-medium transition-colors disabled:opacity-45"
                        >
                          {isOpening ? 'Opening...' : 'Review matches'}
                        </button>
                      ) : !hasLocation ? (
                        <Link
                          href={`/observation/confirm?queueId=${encodeURIComponent(item.id)}`}
                          className="px-3.5 py-1.5 rounded-[3px] bg-ochre text-vellum-tint hover:bg-ochre-light font-garamond text-sm font-medium transition-colors"
                        >
                          Pin location
                        </Link>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleOpenSpecimen(item)}
                          disabled={!isOnline || isItemIdentifying || isBusy || isOpening || isDiscarding}
                          className="px-3.5 py-1.5 rounded-[3px] bg-oxblood hover:bg-oxblood-dark text-vellum-tint font-garamond text-sm font-medium transition-colors disabled:opacity-45"
                        >
                          {isOpening
                            ? 'Opening...'
                            : isItemIdentifying
                              ? 'Identifying...'
                              : 'Identify'}
                        </button>
                      )}

                      {!isReady && hasLocation && (
                        <Link
                          href={`/observation/confirm?queueId=${encodeURIComponent(item.id)}`}
                          className="px-2.5 py-1.5 rounded-[3px] border border-ink/20 bg-vellum/60 hover:bg-vellum text-ink-soft hover:text-ink font-garamond text-sm transition-colors"
                        >
                          Edit
                        </Link>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => handleDiscard(item)}
                      disabled={isItemIdentifying || isDiscarding || isIdentifyingAll}
                      className="text-xs font-garamond text-ink-muted hover:text-madder transition-colors px-2 py-1 disabled:opacity-40"
                    >
                      {isDiscarding ? 'Discarding...' : 'Discard'}
                    </button>
                  </div>
                </motion.article>
              );
            })}
          </motion.div>
        )}
      </motion.div>
    </div>
  );
}
