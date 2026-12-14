'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { CloseIcon } from '@/components/ui/ArchivalIcons';
import { useT } from '@/lib/i18n';

const MAX_OUTPUT_DIM = 1600;
const JPEG_QUALITY = 0.85;
const CANVAS_PAD = 14;
const HANDLE_HIT_RADIUS = 26;
const MIN_DISPLAY_CROP_PX = 48;

type AspectMode = 'free' | 'square';
type DragHandle = 'move' | 'nw' | 'ne' | 'sw' | 'se';

interface CropRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface DisplayMetrics {
  displayW: number;
  displayH: number;
  scale: number;
}

export interface ImageCropModalProps {
  /** Raw base64 JPEG string or full data URL (data:image/...;base64,...) */
  imageSrc: string;
  /** Initial aspect preset */
  initialAspect?: AspectMode;
  /** Called with cropped JPEG data URL (<=1600px on longest side) */
  onApply: (croppedDataUrl: string) => void;
  /** Called when the user cancels or presses Escape */
  onCancel: () => void;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function toDataUrl(src: string): string {
  return src.startsWith('data:') ? src : `data:image/jpeg;base64,${src}`;
}

function makeCenteredSquare(rect: CropRect, imgW: number, imgH: number): CropRect {
  const side = Math.min(rect.width, rect.height, imgW, imgH);
  const cx = rect.x + rect.width / 2;
  const cy = rect.y + rect.height / 2;
  const x = clamp(cx - side / 2, 0, imgW - side);
  const y = clamp(cy - side / 2, 0, imgH - side);
  return { x, y, width: side, height: side };
}

export default function ImageCropModal({
  imageSrc,
  initialAspect = 'free',
  onApply,
  onCancel,
}: ImageCropModalProps) {
  const { t } = useT();
  const dialogRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const metricsRef = useRef<DisplayMetrics>({ displayW: 0, displayH: 0, scale: 1 });

  const dragRef = useRef<{
    handle: DragHandle;
    pointerId: number;
    startImgX: number;
    startImgY: number;
    startRect: CropRect;
  } | null>(null);

  const [aspect, setAspect] = useState<AspectMode>(initialAspect);
  const [imgSize, setImgSize] = useState<{ width: number; height: number } | null>(null);
  const [cropRect, setCropRect] = useState<CropRect | null>(null);
  const [containerSize, setContainerSize] = useState<{ width: number; height: number }>({
    width: 320,
    height: 360,
  });
  const [loadError, setLoadError] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string>('default');
  const [isApplying, setIsApplying] = useState(false);

  // Close on Escape, focus dialog, and lock background scroll while open
  useEffect(() => {
    dialogRef.current?.focus();
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCancel();
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [onCancel]);

  // Measure available canvas stage area
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setContainerSize({ width: rect.width, height: rect.height });
      }
    };

    updateSize();

    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(updateSize);
      observer.observe(el);
      return () => observer.disconnect();
    }

    window.addEventListener('resize', updateSize);
    return () => window.removeEventListener('resize', updateSize);
  }, []);

  // Load source image
  useEffect(() => {
    let cancelled = false;
    setLoadError(null);
    setImgSize(null);
    setCropRect(null);

    const img = new window.Image();
    img.onload = () => {
      if (cancelled) return;
      const w = img.naturalWidth || img.width;
      const h = img.naturalHeight || img.height;
      if (!w || !h) {
        setLoadError(t('crop.loadError'));
        return;
      }
      imgRef.current = img;
      setImgSize({ width: w, height: h });
      const fullRect: CropRect = { x: 0, y: 0, width: w, height: h };
      setCropRect(initialAspect === 'square' ? makeCenteredSquare(fullRect, w, h) : fullRect);
    };
    img.onerror = () => {
      if (!cancelled) {
        setLoadError(t('crop.loadError'));
      }
    };
    img.src = toDataUrl(imageSrc);

    return () => {
      cancelled = true;
    };
  }, [imageSrc, initialAspect, t]);

  // Redraw interactive canvas whenever image, crop rect, or container size changes
  useEffect(() => {
    const canvas = canvasRef.current;
    const img = imgRef.current;
    if (!canvas || !img || !imgSize || !cropRect) return;

    const availW = Math.max(80, containerSize.width - CANVAS_PAD * 2);
    const availH = Math.max(80, containerSize.height - CANVAS_PAD * 2);
    const scale = Math.min(availW / imgSize.width, availH / imgSize.height);
    const displayW = Math.max(1, Math.round(imgSize.width * scale));
    const displayH = Math.max(1, Math.round(imgSize.height * scale));
    const cssW = displayW + CANVAS_PAD * 2;
    const cssH = displayH + CANVAS_PAD * 2;

    metricsRef.current = { displayW, displayH, scale };

    const dpr = typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1;
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    // Draw full photo
    ctx.drawImage(img, CANVAS_PAD, CANVAS_PAD, displayW, displayH);

    // Crop box in canvas CSS coordinates
    const cx = CANVAS_PAD + cropRect.x * scale;
    const cy = CANVAS_PAD + cropRect.y * scale;
    const cw = cropRect.width * scale;
    const ch = cropRect.height * scale;

    // Darkened mask outside crop area
    ctx.fillStyle = 'rgba(21, 17, 13, 0.6)';
    // Top band
    ctx.fillRect(CANVAS_PAD, CANVAS_PAD, displayW, Math.max(0, cy - CANVAS_PAD));
    // Bottom band
    const bottomY = cy + ch;
    ctx.fillRect(
      CANVAS_PAD,
      bottomY,
      displayW,
      Math.max(0, CANVAS_PAD + displayH - bottomY)
    );
    // Left band
    ctx.fillRect(CANVAS_PAD, cy, Math.max(0, cx - CANVAS_PAD), ch);
    // Right band
    const rightX = cx + cw;
    ctx.fillRect(
      rightX,
      cy,
      Math.max(0, CANVAS_PAD + displayW - rightX),
      ch
    );

    // Subtle rule-of-thirds guides
    ctx.strokeStyle = 'rgba(250, 244, 230, 0.32)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(cx + cw / 3, cy);
    ctx.lineTo(cx + cw / 3, cy + ch);
    ctx.moveTo(cx + (2 * cw) / 3, cy);
    ctx.lineTo(cx + (2 * cw) / 3, cy + ch);
    ctx.moveTo(cx, cy + ch / 3);
    ctx.lineTo(cx + cw, cy + ch / 3);
    ctx.moveTo(cx, cy + (2 * ch) / 3);
    ctx.lineTo(cx + cw, cy + (2 * ch) / 3);
    ctx.stroke();

    // Crop border
    ctx.strokeStyle = 'rgba(250, 244, 230, 0.95)';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(cx + 0.5, cy + 0.5, Math.max(0, cw - 1), Math.max(0, ch - 1));

    // Corner L-brackets + tactile touch knobs
    const arm = Math.min(18, cw * 0.25, ch * 0.25);
    const corners = [
      { x: cx, y: cy, dx: 1, dy: 1 },
      { x: cx + cw, y: cy, dx: -1, dy: 1 },
      { x: cx, y: cy + ch, dx: 1, dy: -1 },
      { x: cx + cw, y: cy + ch, dx: -1, dy: -1 },
    ];

    ctx.strokeStyle = '#faf4e6';
    ctx.lineWidth = 3;
    ctx.lineCap = 'square';
    for (const c of corners) {
      ctx.beginPath();
      ctx.moveTo(c.x, c.y + c.dy * arm);
      ctx.lineTo(c.x, c.y);
      ctx.lineTo(c.x + c.dx * arm, c.y);
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(c.x, c.y, 5, 0, Math.PI * 2);
      ctx.fillStyle = '#faf4e6';
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = '#241911';
      ctx.stroke();
      ctx.lineWidth = 3;
      ctx.strokeStyle = '#faf4e6';
    }
  }, [imgSize, cropRect, containerSize]);

  const getCanvasPoint = useCallback((e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    return {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    };
  }, []);

  const hitTestHandle = useCallback(
    (canvasX: number, canvasY: number): DragHandle | null => {
      if (!cropRect) return null;
      const { scale } = metricsRef.current;
      const cx = CANVAS_PAD + cropRect.x * scale;
      const cy = CANVAS_PAD + cropRect.y * scale;
      const cw = cropRect.width * scale;
      const ch = cropRect.height * scale;

      const corners: { id: DragHandle; x: number; y: number }[] = [
        { id: 'nw', x: cx, y: cy },
        { id: 'ne', x: cx + cw, y: cy },
        { id: 'sw', x: cx, y: cy + ch },
        { id: 'se', x: cx + cw, y: cy + ch },
      ];

      let bestHandle: DragHandle | null = null;
      let bestDist = HANDLE_HIT_RADIUS;
      for (const corner of corners) {
        const dist = Math.hypot(canvasX - corner.x, canvasY - corner.y);
        if (dist <= bestDist) {
          bestDist = dist;
          bestHandle = corner.id;
        }
      }
      if (bestHandle) return bestHandle;

      if (canvasX >= cx && canvasX <= cx + cw && canvasY >= cy && canvasY <= cy + ch) {
        return 'move';
      }

      return null;
    },
    [cropRect]
  );

  const cursorForHandle = (handle: DragHandle | null, dragging: boolean): string => {
    switch (handle) {
      case 'nw':
      case 'se':
        return 'nwse-resize';
      case 'ne':
      case 'sw':
        return 'nesw-resize';
      case 'move':
        return dragging ? 'grabbing' : 'grab';
      default:
        return 'default';
    }
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!cropRect || !imgSize) return;
    const pt = getCanvasPoint(e);
    if (!pt) return;

    const handle = hitTestHandle(pt.x, pt.y);
    if (!handle) return;

    e.preventDefault();
    const { scale } = metricsRef.current;
    dragRef.current = {
      handle,
      pointerId: e.pointerId,
      startImgX: (pt.x - CANVAS_PAD) / scale,
      startImgY: (pt.y - CANVAS_PAD) / scale,
      startRect: { ...cropRect },
    };
    setCursor(cursorForHandle(handle, true));
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const pt = getCanvasPoint(e);
    if (!pt || !imgSize) return;

    const drag = dragRef.current;
    if (!drag) {
      setCursor(cursorForHandle(hitTestHandle(pt.x, pt.y), false));
      return;
    }

    if (drag.pointerId !== e.pointerId) return;
    e.preventDefault();

    const { scale } = metricsRef.current;
    const imgW = imgSize.width;
    const imgH = imgSize.height;
    const minSize = Math.min(
      Math.min(imgW, imgH),
      Math.max(32, Math.round(MIN_DISPLAY_CROP_PX / Math.max(scale, 0.05)))
    );

    const curImgX = (pt.x - CANVAS_PAD) / scale;
    const curImgY = (pt.y - CANVAS_PAD) / scale;
    const start = drag.startRect;

    if (drag.handle === 'move') {
      const dx = curImgX - drag.startImgX;
      const dy = curImgY - drag.startImgY;
      setCropRect({
        x: clamp(start.x + dx, 0, imgW - start.width),
        y: clamp(start.y + dy, 0, imgH - start.height),
        width: start.width,
        height: start.height,
      });
      return;
    }

    if (aspect === 'square') {
      if (drag.handle === 'se') {
        const ax = start.x;
        const ay = start.y;
        const maxSide = Math.min(imgW - ax, imgH - ay);
        const desired = Math.max(curImgX - ax, curImgY - ay);
        const side = clamp(desired, minSize, maxSide);
        setCropRect({ x: ax, y: ay, width: side, height: side });
      } else if (drag.handle === 'sw') {
        const ax = start.x + start.width;
        const ay = start.y;
        const maxSide = Math.min(ax, imgH - ay);
        const desired = Math.max(ax - curImgX, curImgY - ay);
        const side = clamp(desired, minSize, maxSide);
        setCropRect({ x: ax - side, y: ay, width: side, height: side });
      } else if (drag.handle === 'ne') {
        const ax = start.x;
        const ay = start.y + start.height;
        const maxSide = Math.min(imgW - ax, ay);
        const desired = Math.max(curImgX - ax, ay - curImgY);
        const side = clamp(desired, minSize, maxSide);
        setCropRect({ x: ax, y: ay - side, width: side, height: side });
      } else if (drag.handle === 'nw') {
        const ax = start.x + start.width;
        const ay = start.y + start.height;
        const maxSide = Math.min(ax, ay);
        const desired = Math.max(ax - curImgX, ay - curImgY);
        const side = clamp(desired, minSize, maxSide);
        setCropRect({ x: ax - side, y: ay - side, width: side, height: side });
      }
      return;
    }

    // Free-aspect corner resize with strict minimum size and image bounds clamping
    const right = start.x + start.width;
    const bottom = start.y + start.height;

    if (drag.handle === 'se') {
      const nextRight = clamp(curImgX, start.x + minSize, imgW);
      const nextBottom = clamp(curImgY, start.y + minSize, imgH);
      setCropRect({
        x: start.x,
        y: start.y,
        width: nextRight - start.x,
        height: nextBottom - start.y,
      });
    } else if (drag.handle === 'sw') {
      const nextLeft = clamp(curImgX, 0, right - minSize);
      const nextBottom = clamp(curImgY, start.y + minSize, imgH);
      setCropRect({
        x: nextLeft,
        y: start.y,
        width: right - nextLeft,
        height: nextBottom - start.y,
      });
    } else if (drag.handle === 'ne') {
      const nextRight = clamp(curImgX, start.x + minSize, imgW);
      const nextTop = clamp(curImgY, 0, bottom - minSize);
      setCropRect({
        x: start.x,
        y: nextTop,
        width: nextRight - start.x,
        height: bottom - nextTop,
      });
    } else if (drag.handle === 'nw') {
      const nextLeft = clamp(curImgX, 0, right - minSize);
      const nextTop = clamp(curImgY, 0, bottom - minSize);
      setCropRect({
        x: nextLeft,
        y: nextTop,
        width: right - nextLeft,
        height: bottom - nextTop,
      });
    }
  };

  const handlePointerUpOrCancel = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (dragRef.current && dragRef.current.pointerId === e.pointerId) {
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
      dragRef.current = null;
      setCursor('default');
    }
  };

  const handleSelectAspect = (next: AspectMode) => {
    setAspect(next);
    if (next === 'square' && cropRect && imgSize) {
      setCropRect(makeCenteredSquare(cropRect, imgSize.width, imgSize.height));
    }
  };

  const handleReset = () => {
    if (!imgSize) return;
    setAspect('free');
    setCropRect({ x: 0, y: 0, width: imgSize.width, height: imgSize.height });
  };

  const handleApply = () => {
    const img = imgRef.current;
    if (!img || !imgSize || !cropRect || isApplying) return;

    setIsApplying(true);
    try {
      const sx = clamp(Math.round(cropRect.x), 0, imgSize.width - 1);
      const sy = clamp(Math.round(cropRect.y), 0, imgSize.height - 1);
      const sw = clamp(Math.round(cropRect.width), 1, imgSize.width - sx);
      const sh = clamp(Math.round(cropRect.height), 1, imgSize.height - sy);

      let outW = sw;
      let outH = sh;
      if (outW > MAX_OUTPUT_DIM || outH > MAX_OUTPUT_DIM) {
        const ratio = MAX_OUTPUT_DIM / Math.max(outW, outH);
        outW = Math.max(1, Math.round(outW * ratio));
        outH = Math.max(1, Math.round(outH * ratio));
      }

      const offscreen = document.createElement('canvas');
      offscreen.width = outW;
      offscreen.height = outH;
      const ctx = offscreen.getContext('2d');
      if (!ctx) {
        setLoadError(t('crop.processError'));
        setIsApplying(false);
        return;
      }

      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, outW, outH);
      const dataUrl = offscreen.toDataURL('image/jpeg', JPEG_QUALITY);
      onApply(dataUrl);
    } catch {
      setLoadError(t('crop.processError'));
      setIsApplying(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="crop-modal-title"
      className="fixed inset-0 z-50 bg-ink/80 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onCancel();
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="folio-card-solid rounded-xl w-full max-w-md overflow-hidden flex flex-col max-h-[92vh] focus:outline-none"
      >
        <div className="flex items-center justify-between px-4 py-3 border-b border-ink/15">
          <h2 id="crop-modal-title" className="font-old-standard text-lg text-ink">
            {t('crop.title')}
          </h2>
          <button
            type="button"
            onClick={onCancel}
            aria-label={t('crop.closeAria')}
            className="w-8 h-8 rounded-md flex items-center justify-center text-ink-muted hover:text-ink hover:bg-ink/5 transition-colors"
          >
            <CloseIcon size={17} />
          </button>
        </div>

        <div className="px-4 pt-3 pb-2 flex items-center justify-between gap-2">
          <div className="inline-flex items-center gap-1.5" role="group" aria-label={t('crop.aspectGroupAria')}>
            <button
              type="button"
              onClick={() => handleSelectAspect('free')}
              aria-pressed={aspect === 'free'}
              className={`px-3 py-1 rounded-md border text-sm font-garamond transition-colors ${
                aspect === 'free'
                  ? 'bg-verdigris text-vellum-tint border-verdigris-dark'
                  : 'folio-plate text-ink-soft hover:text-ink border-ink/20'
              }`}
            >
              {t('crop.free')}
            </button>
            <button
              type="button"
              onClick={() => handleSelectAspect('square')}
              aria-pressed={aspect === 'square'}
              className={`px-3 py-1 rounded-md border text-sm font-garamond transition-colors ${
                aspect === 'square'
                  ? 'bg-verdigris text-vellum-tint border-verdigris-dark'
                  : 'folio-plate text-ink-soft hover:text-ink border-ink/20'
              }`}
            >
              {t('crop.square')}
            </button>
          </div>

          <button
            type="button"
            onClick={handleReset}
            disabled={!imgSize}
            className="text-sm font-garamond text-oxblood hover:underline underline-offset-2 disabled:opacity-40"
          >
            {t('common.reset')}
          </button>
        </div>

        <div className="px-4 py-2 flex-1 min-h-0 flex flex-col items-center justify-center">
          <div
            ref={containerRef}
            className="w-full h-[52vh] max-h-[400px] min-h-[220px] rounded-lg bg-[#1c1611] flex items-center justify-center overflow-hidden"
          >
            {loadError ? (
              <p role="alert" className="font-garamond text-sm text-vellum-tint/90 px-6 text-center">
                {loadError}
              </p>
            ) : !imgSize ? (
              <p className="font-garamond italic text-sm text-vellum-tint/75">
                {t('crop.loading')}
              </p>
            ) : (
              <canvas
                ref={canvasRef}
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={handlePointerUpOrCancel}
                onPointerCancel={handlePointerUpOrCancel}
                style={{ cursor }}
                className="touch-none select-none block"
                aria-label={t('crop.canvasAria')}
              />
            )}
          </div>
          <p className="mt-2 text-xs font-garamond italic text-ink-muted text-center">
            {t('crop.hint')}
          </p>
        </div>

        <div className="px-4 py-3 border-t border-ink/15 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="btn-secondary text-base py-2 px-4"
          >
            {t('common.cancel')}
          </button>
          <button
            type="button"
            onClick={handleApply}
            disabled={!cropRect || !!loadError || isApplying}
            className="btn-primary text-base py-2 px-5"
          >
            {isApplying ? t('crop.applying') : t('crop.apply')}
          </button>
        </div>
      </div>
    </div>
  );
}
