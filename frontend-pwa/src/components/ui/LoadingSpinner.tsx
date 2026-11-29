'use client';

import React from 'react';

interface LoadingSpinnerProps {
  size?: 'sm' | 'md' | 'lg';
  label?: string;
  className?: string;
}

export default function LoadingSpinner({
  size = 'md',
  label,
  className = '',
}: LoadingSpinnerProps) {
  const px = size === 'sm' ? 20 : size === 'lg' ? 44 : 32;

  return (
    <div className={`flex flex-col items-center justify-center gap-3 ${className}`} role="status">
      <svg
        width={px}
        height={px}
        viewBox="0 0 40 40"
        className="animate-spin text-oxblood"
        style={{ animationDuration: '1.1s' }}
        aria-hidden="true"
      >
        <circle
          cx="20"
          cy="20"
          r="16"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeOpacity="0.18"
        />
        <path
          d="M20 4 A16 16 0 0 1 36 20"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
        <circle cx="20" cy="4" r="1.6" fill="currentColor" />
      </svg>
      {label && (
        <p className="font-garamond italic text-base text-ink-soft">{label}</p>
      )}
    </div>
  );
}
