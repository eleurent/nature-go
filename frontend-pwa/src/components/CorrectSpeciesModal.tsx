'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import { motion } from 'framer-motion';
import { api, endpoints } from '@/lib/api';
import { resolveMediaUrl } from '@/lib/media';
import { CloseIcon } from '@/components/ui/ArchivalIcons';
import { EASE_FOLIO, modalBackdrop } from '@/lib/motion';

export type SpeciesDiscipline = 'bird' | 'plant' | 'insect';

export interface IdentificationCandidate {
  confidence: number;
  species: {
    id: number;
    display_name?: string;
    commonNames?: string[];
    scientificNameWithoutAuthor: string;
    type?: string;
    illustration_url?: string | null;
  };
}

export interface CorrectSpeciesObservation {
  id: number;
  type?: string;
  organ?: string;
  species?: number | null;
  identification_response?: {
    results?: IdentificationCandidate[];
  } | null;
}

interface SpeciesSearchResult {
  id: number;
  commonNames: string[];
  scientificNameWithoutAuthor: string;
  type: SpeciesDiscipline;
  illustration_url: string | null;
}

interface CorrectSpeciesModalProps {
  observation: CorrectSpeciesObservation;
  currentSpeciesId: number;
  currentSpeciesType?: string;
  onClose: () => void;
  onReassigned: (newSpeciesId: number, updatedObservation: CorrectSpeciesObservation) => void;
  onObservationUpdated?: (updatedObservation: CorrectSpeciesObservation) => void;
}

const DISCIPLINES: { value: SpeciesDiscipline; label: string }[] = [
  { value: 'bird', label: 'Bird' },
  { value: 'plant', label: 'Plant' },
  { value: 'insect', label: 'Insect' },
];

const SEARCH_FILTERS: { value: 'all' | SpeciesDiscipline; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'bird', label: 'Bird' },
  { value: 'plant', label: 'Plant' },
  { value: 'insect', label: 'Insect' },
];

function normalizeDiscipline(raw?: string): SpeciesDiscipline {
  if (raw === 'plant' || raw === 'insect' || raw === 'bird') {
    return raw;
  }
  return 'bird';
}

function getApiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { error?: string; detail?: string } | undefined;
    if (typeof data?.error === 'string' && data.error.trim()) {
      return data.error;
    }
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
    if (error.response?.status === 429) {
      return 'Too many requests right now. Please wait a moment and try again.';
    }
  }
  return fallback;
}

function getSpeciesLabel(species: {
  display_name?: string;
  commonNames?: string[];
  scientificNameWithoutAuthor: string;
}): string {
  if (species.commonNames && species.commonNames.length > 0 && species.commonNames[0]) {
    return species.commonNames[0];
  }
  if (species.display_name) {
    return species.display_name;
  }
  return species.scientificNameWithoutAuthor;
}

export default function CorrectSpeciesModal({
  observation,
  currentSpeciesId,
  currentSpeciesType,
  onClose,
  onReassigned,
  onObservationUpdated,
}: CorrectSpeciesModalProps) {
  const [localObservation, setLocalObservation] =
    useState<CorrectSpeciesObservation>(observation);
  const [reidentifyType, setReidentifyType] = useState<SpeciesDiscipline>(
    normalizeDiscipline(observation.type || currentSpeciesType)
  );
  const [isReidentifying, setIsReidentifying] = useState(false);
  const [reidentifyNotice, setReidentifyNotice] = useState<string | null>(null);
  const [assigningKey, setAssigningKey] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchTypeFilter, setSearchTypeFilter] = useState<'all' | SpeciesDiscipline>('all');
  const [searchResults, setSearchResults] = useState<SpeciesSearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [brokenSearchThumbs, setBrokenSearchThumbs] = useState<Record<number, boolean>>({});
  const searchRequestIdRef = useRef(0);

  const isBusy = isReidentifying || assigningKey !== null;

  useEffect(() => {
    setLocalObservation(observation);
  }, [observation]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isBusy) {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose, isBusy]);

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (!trimmed) {
      searchRequestIdRef.current += 1;
      setSearchResults([]);
      setIsSearching(false);
      setSearchError(null);
      return;
    }

    const reqId = ++searchRequestIdRef.current;
    setIsSearching(true);
    setSearchError(null);

    const timer = window.setTimeout(async () => {
      try {
        const params: Record<string, string> = { q: trimmed };
        if (searchTypeFilter !== 'all') {
          params.type = searchTypeFilter;
        }
        const response = await api.get<SpeciesSearchResult[]>(endpoints.species.search, {
          params,
        });
        if (searchRequestIdRef.current !== reqId) return;
        setSearchResults(Array.isArray(response.data) ? response.data : []);
      } catch (err) {
        if (searchRequestIdRef.current !== reqId) return;
        console.error('Species search failed:', err);
        setSearchError('Could not search species right now.');
        setSearchResults([]);
      } finally {
        if (searchRequestIdRef.current === reqId) {
          setIsSearching(false);
        }
      }
    }, 300);

    return () => {
      window.clearTimeout(timer);
    };
  }, [searchQuery, searchTypeFilter]);

  const alternativeCandidates = useMemo(() => {
    const raw = localObservation.identification_response?.results;
    if (!Array.isArray(raw)) return [];
    return raw
      .map((candidate, originalIndex) => ({ candidate, originalIndex }))
      .filter(({ candidate }) => candidate?.species && candidate.species.id !== currentSpeciesId);
  }, [localObservation.identification_response, currentSpeciesId]);

  const handleReidentify = async () => {
    if (isBusy) return;
    setIsReidentifying(true);
    setActionError(null);
    setReidentifyNotice(null);

    try {
      const payload: { reidentify: true; type: SpeciesDiscipline; organ?: string } = {
        reidentify: true,
        type: reidentifyType,
      };
      if (reidentifyType === 'plant' && localObservation.organ) {
        payload.organ = localObservation.organ;
      }

      const response = await api.post<CorrectSpeciesObservation>(
        endpoints.observations.correct(localObservation.id),
        payload,
        { timeout: 60000 }
      );
      const updated = response.data;
      setLocalObservation(updated);
      onObservationUpdated?.(updated);

      const newResults = updated.identification_response?.results ?? [];
      const altCount = newResults.filter(
        (c) => c?.species && c.species.id !== currentSpeciesId
      ).length;
      setReidentifyNotice(
        altCount > 0
          ? 'Updated suggested matches.'
          : 'Re-identification finished with no other suggested matches.'
      );
    } catch (err) {
      console.error('Failed to re-identify observation:', err);
      setActionError(
        getApiErrorMessage(err, 'Could not re-identify this photo. Please try again.')
      );
    } finally {
      setIsReidentifying(false);
    }
  };

  const handleAssignCandidate = async (candidateIndex: number, fallbackSpeciesId: number) => {
    if (isBusy) return;
    const key = `cand-${candidateIndex}`;
    setAssigningKey(key);
    setActionError(null);

    try {
      const response = await api.post<CorrectSpeciesObservation>(
        endpoints.observations.correct(localObservation.id),
        { candidate_index: candidateIndex }
      );
      const newSpeciesId =
        typeof response.data?.species === 'number' ? response.data.species : fallbackSpeciesId;
      onReassigned(newSpeciesId, response.data);
    } catch (err) {
      console.error('Failed to assign candidate species:', err);
      setActionError(
        getApiErrorMessage(err, 'Could not update the species. Please try again.')
      );
      setAssigningKey(null);
    }
  };

  const handleAssignSpeciesId = async (speciesId: number) => {
    if (isBusy) return;
    const key = `sp-${speciesId}`;
    setAssigningKey(key);
    setActionError(null);

    try {
      const response = await api.post<CorrectSpeciesObservation>(
        endpoints.observations.correct(localObservation.id),
        { species_id: speciesId }
      );
      const newSpeciesId =
        typeof response.data?.species === 'number' ? response.data.species : speciesId;
      onReassigned(newSpeciesId, response.data);
    } catch (err) {
      console.error('Failed to assign searched species:', err);
      setActionError(
        getApiErrorMessage(err, 'Could not update the species. Please try again.')
      );
      setAssigningKey(null);
    }
  };

  return (
    <motion.div
      role="dialog"
      aria-modal="true"
      aria-labelledby="correct-species-title"
      variants={modalBackdrop}
      initial="hidden"
      animate="visible"
      exit="exit"
      className="fixed inset-0 z-[1000] bg-ink/80 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={() => {
        if (!isBusy) onClose();
      }}
    >
      <motion.div
        initial={{ scale: 0.96, opacity: 0, y: 8 }}
        animate={{ scale: 1, opacity: 1, y: 0 }}
        exit={{ scale: 0.97, opacity: 0, y: 6 }}
        transition={{ duration: 0.24, ease: EASE_FOLIO }}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md max-h-[86vh] flex flex-col rounded-[4px] border border-ink/25 bg-vellum shadow-folio-lg overflow-hidden"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-3 border-b border-ink/15 bg-vellum-tint/70">
          <div>
            <h2
              id="correct-species-title"
              className="font-old-standard text-xl text-ink leading-snug"
            >
              Change species
            </h2>
            <p className="font-garamond italic text-sm text-ink-soft mt-0.5">
              Pick another match, re-identify this photo, or search the catalog.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isBusy}
            aria-label="Close dialog"
            className="p-1.5 rounded-[3px] text-ink-muted hover:text-ink hover:bg-ink/5 transition-colors disabled:opacity-40"
          >
            <CloseIcon size={18} />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">
          {actionError && (
            <div
              role="alert"
              className="px-3.5 py-2.5 rounded-[3px] border border-madder/35 bg-madder/5 text-sm font-garamond text-madder"
            >
              {actionError}
            </div>
          )}

          {/* Alternative candidates from identification_response */}
          <section aria-labelledby="suggested-matches-heading">
            <h3
              id="suggested-matches-heading"
              className="font-garamond font-semibold text-sm text-ink-soft mb-2"
            >
              Suggested matches
            </h3>

            {alternativeCandidates.length > 0 ? (
              <div className="space-y-2">
                {alternativeCandidates.map(({ candidate, originalIndex }) => {
                  const pct = Math.round((candidate.confidence ?? 0) * 100);
                  const key = `cand-${originalIndex}`;
                  const isThisSaving = assigningKey === key;
                  return (
                    <div
                      key={`${candidate.species.id}-${originalIndex}`}
                      className="flex items-center justify-between gap-3 px-3 py-2.5 rounded-[3px] border border-ink/15 bg-vellum-tint/65"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="font-garamond font-medium text-base text-ink leading-snug truncate">
                          {getSpeciesLabel(candidate.species)}
                        </p>
                        <div className="flex items-center gap-2 text-xs font-garamond text-ink-muted">
                          <span className="italic truncate">
                            {candidate.species.scientificNameWithoutAuthor}
                          </span>
                          <span aria-hidden="true">·</span>
                          <span className="tabular-nums flex-shrink-0">{pct}%</span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleAssignCandidate(originalIndex, candidate.species.id)}
                        disabled={isBusy}
                        className="px-3 py-1.5 rounded-[3px] bg-verdigris hover:bg-verdigris-dark text-vellum-tint font-garamond text-sm font-medium transition-colors disabled:opacity-45 flex-shrink-0"
                      >
                        {isThisSaving ? 'Saving...' : 'Select'}
                      </button>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="font-garamond italic text-sm text-ink-muted">
                No other suggested matches saved for this photo.
              </p>
            )}
          </section>

          {/* Re-identify photo */}
          <section
            aria-labelledby="reidentify-heading"
            className="pt-4 border-t border-ink/12 space-y-2.5"
          >
            <h3
              id="reidentify-heading"
              className="font-garamond font-semibold text-sm text-ink-soft"
            >
              Re-identify photo
            </h3>

            <div className="flex items-center gap-1.5" role="group" aria-label="Species group for re-identification">
              {DISCIPLINES.map((item) => {
                const active = reidentifyType === item.value;
                return (
                  <button
                    key={item.value}
                    type="button"
                    onClick={() => setReidentifyType(item.value)}
                    disabled={isBusy}
                    aria-pressed={active}
                    className={`flex-1 py-1.5 px-2.5 rounded-[3px] border font-garamond text-sm transition-colors disabled:opacity-45 ${
                      active
                        ? 'bg-oxblood text-vellum-tint border-oxblood-dark font-medium'
                        : 'bg-vellum-tint/70 text-ink border-ink/20 hover:border-oxblood/60'
                    }`}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={handleReidentify}
              disabled={isBusy}
              className="btn-secondary w-full text-sm py-2 px-4 inline-flex items-center justify-center gap-2 disabled:opacity-45"
            >
              {isReidentifying && (
                <span
                  className="w-3.5 h-3.5 rounded-full border-2 border-oxblood border-t-transparent animate-spin"
                  aria-hidden="true"
                />
              )}
              <span>{isReidentifying ? 'Re-identifying photo...' : 'Re-identify photo'}</span>
            </button>

            {reidentifyNotice && !isReidentifying && (
              <p role="status" className="text-xs font-garamond italic text-verdigris">
                {reidentifyNotice}
              </p>
            )}
          </section>

          {/* Search species */}
          <section
            aria-labelledby="search-species-heading"
            className="pt-4 border-t border-ink/12 space-y-2.5"
          >
            <label
              id="search-species-heading"
              htmlFor="correct-species-search-input"
              className="block font-garamond font-semibold text-sm text-ink-soft"
            >
              Search species
            </label>

            <input
              id="correct-species-search-input"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              disabled={assigningKey !== null}
              placeholder="Search common or scientific name..."
              className="w-full px-3.5 py-2 rounded-[3px] bg-vellum-tint/85 border border-ink/22 font-garamond text-base text-ink placeholder:text-ink-muted focus:outline-none focus:border-oxblood disabled:opacity-50"
            />

            <div className="flex items-center gap-1.5" role="group" aria-label="Filter search by species group">
              {SEARCH_FILTERS.map((f) => {
                const active = searchTypeFilter === f.value;
                return (
                  <button
                    key={f.value}
                    type="button"
                    onClick={() => setSearchTypeFilter(f.value)}
                    disabled={assigningKey !== null}
                    aria-pressed={active}
                    className={`px-2.5 py-0.5 rounded-[3px] border text-xs font-garamond transition-colors ${
                      active
                        ? 'bg-ink/10 border-ink/35 text-ink font-medium'
                        : 'bg-transparent border-ink/15 text-ink-muted hover:text-ink'
                    }`}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>

            {isSearching && (
              <p className="text-xs font-garamond italic text-ink-muted py-1" role="status">
                Searching...
              </p>
            )}

            {searchError && !isSearching && (
              <p role="alert" className="text-xs font-garamond text-madder py-1">
                {searchError}
              </p>
            )}

            {!isSearching && !searchError && searchQuery.trim() && searchResults.length === 0 && (
              <p className="text-sm font-garamond italic text-ink-muted py-1">
                No matching species found.
              </p>
            )}

            {searchResults.length > 0 && (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-0.5">
                {searchResults.map((item) => {
                  const thumbUrl = resolveMediaUrl(item.illustration_url);
                  const isCurrent = item.id === currentSpeciesId;
                  const key = `sp-${item.id}`;
                  const isThisSaving = assigningKey === key;

                  return (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-2.5 px-3 py-2 rounded-[3px] border border-ink/15 bg-vellum-tint/65"
                    >
                      <div className="flex items-center gap-2.5 min-w-0 flex-1">
                        {thumbUrl && !brokenSearchThumbs[item.id] && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={thumbUrl}
                            alt=""
                            onError={() =>
                              setBrokenSearchThumbs((prev) => ({ ...prev, [item.id]: true }))
                            }
                            className="w-9 h-9 object-contain flex-shrink-0"
                          />
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="font-garamond font-medium text-base text-ink leading-snug truncate">
                            {getSpeciesLabel(item)}
                          </p>
                          <p className="text-xs font-garamond text-ink-muted truncate">
                            <span className="italic">{item.scientificNameWithoutAuthor}</span>
                            <span aria-hidden="true"> · </span>
                            <span>{item.type}</span>
                          </p>
                        </div>
                      </div>

                      {isCurrent ? (
                        <span className="text-xs font-garamond italic text-ink-muted flex-shrink-0 px-2">
                          Current
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleAssignSpeciesId(item.id)}
                          disabled={isBusy}
                          className="px-3 py-1.5 rounded-[3px] bg-verdigris hover:bg-verdigris-dark text-vellum-tint font-garamond text-sm font-medium transition-colors disabled:opacity-45 flex-shrink-0"
                        >
                          {isThisSaving ? 'Saving...' : 'Select'}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-ink/15 bg-vellum-tint/50 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            disabled={isBusy}
            className="text-sm font-garamond text-ink-soft hover:text-ink px-3 py-1 disabled:opacity-45"
          >
            Cancel
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}
