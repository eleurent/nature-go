'use client';

import React from 'react';

// Museum medal palette: bright antique gold, pewter silver, warm bronze, unengraved vellum
export const LEVEL_PALETTE = {
  Gold: {
    ring: '#c8960c',
    bg: '#fef8dc',
    icon: '#b8860b',
    label: '#8a6006',
  },
  Silver: {
    ring: '#646e78',
    bg: '#f2f3f2',
    icon: '#404952',
    label: '#404952',
  },
  Bronze: {
    ring: '#9c4f26',
    bg: '#f4e3d0',
    icon: '#7c3b1a',
    label: '#6a3216',
  },
  none: {
    ring: '#b8aa96',
    bg: '#eee5d3',
    icon: '#998b78',
    label: '#847664',
  },
} as const;

function LettrineIcon({ name, color, size }: { name: string; color: string; size: number }) {
  const initial = name.charAt(0).toUpperCase();
  const fontSize = Math.round(size * 0.44);
  return (
    <text
      x={size / 2}
      y={size / 2 + fontSize * 0.35}
      textAnchor="middle"
      fontFamily="'Old Standard TT', Georgia, serif"
      fontSize={fontSize}
      fontWeight="bold"
      fontStyle="italic"
      fill={color}
    >
      {initial}
    </text>
  );
}

interface PosterIconProps {
  posterId: string;
  posterName: string;
  level: string | null;
  seenCount: number;
  totalCount: number;
  size?: number;
  showProgress?: boolean;
  showLabel?: boolean;
}

export default function PosterIcon({
  posterId,
  posterName,
  level,
  seenCount,
  totalCount,
  size = 50,
  showProgress = true,
  showLabel = true,
}: PosterIconProps) {
  const [iconLoaded, setIconLoaded] = React.useState(false);
  const imgRef = React.useRef<HTMLImageElement>(null);
  const palette = level ? LEVEL_PALETTE[level as keyof typeof LEVEL_PALETTE] || LEVEL_PALETTE.none : LEVEL_PALETTE.none;
  const progress = totalCount > 0 ? Math.min(1, seenCount / totalCount) : 0;

  const strokeWidth = size >= 56 ? 2.75 : 2.25;
  const radius = (size - strokeWidth - 2) / 2;
  const innerRadius = radius - 3;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - progress);

  const iconInset = strokeWidth + 5;
  const iconSize = size - iconInset * 2;
  const iconSrc = `/images/poster-icons/${posterId}.svg`;

  React.useEffect(() => {
    const img = imgRef.current;
    if (img && img.complete && img.naturalWidth > 0) {
      setIconLoaded(true);
    } else {
      setIconLoaded(false);
    }
  }, [posterId]);

  return (
    <div className="flex flex-col items-center group" style={{ width: size + 18 }}>
      <div
        className="relative transition-transform duration-200 ease-out group-hover:-translate-y-0.5"
        style={{ width: size, height: size }}
      >
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="block drop-shadow-[0_1px_2px_rgba(36,25,17,0.12)]"
        >
          {/* Medallion disc */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill={palette.bg}
            stroke={palette.ring}
            strokeWidth={0.75}
            opacity={0.92}
          />

          {/* Fine inner engraved ring */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={innerRadius}
            fill="none"
            stroke={palette.ring}
            strokeWidth={0.5}
            strokeOpacity={0.28}
          />

          {/* Lettrine fallback */}
          {!iconLoaded && (
            <LettrineIcon name={posterName} color={palette.icon} size={size} />
          )}

          {/* Progress track */}
          {showProgress && (
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={palette.ring}
              strokeWidth={strokeWidth}
              opacity={0.18}
            />
          )}

          {/* Progress arc */}
          {showProgress && progress > 0 && (
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={palette.ring}
              strokeWidth={strokeWidth}
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              strokeLinecap="round"
              transform={`rotate(-90 ${size / 2} ${size / 2})`}
              className="transition-all duration-700 ease-out"
            />
          )}
        </svg>

        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          ref={imgRef}
          src={iconSrc}
          alt=""
          onLoad={() => setIconLoaded(true)}
          onError={() => setIconLoaded(false)}
          style={{ display: 'none' }}
        />

        {iconLoaded && (
          <div
            style={{
              position: 'absolute',
              top: iconInset,
              left: iconInset,
              width: iconSize,
              height: iconSize,
              backgroundColor: palette.icon,
              WebkitMaskImage: `url(${iconSrc})`,
              WebkitMaskSize: 'contain',
              WebkitMaskRepeat: 'no-repeat',
              WebkitMaskPosition: 'center',
              maskImage: `url(${iconSrc})`,
              maskSize: 'contain',
              maskRepeat: 'no-repeat',
              maskPosition: 'center',
            }}
          />
        )}
      </div>

      {showLabel && (
        <span
          className="text-[11px] font-garamond text-center mt-1.5 leading-tight line-clamp-2"
          style={{ width: size + 16, color: palette.label }}
        >
          {posterName}
        </span>
      )}
    </div>
  );
}
