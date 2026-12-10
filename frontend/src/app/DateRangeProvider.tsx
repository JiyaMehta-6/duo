import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

/**
 * Global date range shared by every analytics consumer (Phase 3 promise:
 * one selector in the top bar, one range behind all numbers).
 *
 * Presets are relative to "today"; a custom range is stored explicitly. The
 * selection persists in localStorage so a reload keeps the same window.
 */

export type RangePreset = "30d" | "90d" | "365d" | "custom";

export interface DateRangeValue {
  from: string;
  to: string;
}

const STORAGE_KEY = "duo.dateRange";
const PRESET_DAYS: Record<Exclude<RangePreset, "custom">, number> = {
  "30d": 30,
  "90d": 90,
  "365d": 365,
};

/** ISO date of today (UTC) — the anchor every relative preset is built on. */
export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

/** ISO date of the first day of a window of `days` ending today (inclusive). */
export function isoDaysAgo(days: number, anchor = new Date()): string {
  const start = new Date(anchor);
  start.setUTCDate(start.getUTCDate() - (days - 1));
  return start.toISOString().slice(0, 10);
}

function presetRange(preset: RangePreset): DateRangeValue {
  if (preset === "custom") return { from: isoDaysAgo(90), to: todayIso() };
  return { from: isoDaysAgo(PRESET_DAYS[preset]), to: todayIso() };
}

interface StoredState {
  preset: RangePreset;
  custom: DateRangeValue | null;
}

function loadStored(): StoredState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { preset: "90d", custom: null };
    const parsed = JSON.parse(raw) as Partial<StoredState>;
    const preset =
      parsed.preset === "custom" || PRESET_DAYS[parsed.preset as keyof typeof PRESET_DAYS]
        ? (parsed.preset as RangePreset)
        : "90d";
    const custom =
      preset === "custom" &&
      typeof parsed.custom?.from === "string" &&
      typeof parsed.custom?.to === "string" &&
      parsed.custom.from <= parsed.custom.to
        ? parsed.custom
        : null;
    return { preset, custom };
  } catch {
    // Corrupt storage must never break the app: fall back to the default.
    return { preset: "90d", custom: null };
  }
}

interface DateRangeContextValue {
  from: string;
  to: string;
  preset: RangePreset;
  setPreset: (preset: RangePreset) => void;
  /** Replace the custom range; rejected while `from` is after `to`. */
  setCustomRange: (range: DateRangeValue) => void;
}

const DateRangeContext = createContext<DateRangeContextValue | null>(null);

export function DateRangeProvider({ children }: { children: ReactNode }) {
  const [stored, setStored] = useState<StoredState>(loadStored);

  const persist = useCallback((next: StoredState) => {
    setStored(next);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  }, []);

  const setPreset = useCallback(
    (preset: RangePreset) => {
      persist({ preset, custom: preset === "custom" ? stored.custom : null });
    },
    [persist, stored.custom],
  );

  const setCustomRange = useCallback(
    (range: DateRangeValue) => {
      // Reject inverted input at the source so the backend never sees 422s
      // from the UI's own controls.
      if (!range.from || !range.to || range.from > range.to) return;
      persist({ preset: "custom", custom: range });
    },
    [persist],
  );

  const value = useMemo<DateRangeContextValue>(() => {
    const effective: DateRangeValue =
      stored.preset === "custom" && stored.custom ? stored.custom : presetRange(stored.preset);
    return {
      from: effective.from,
      to: effective.to,
      preset: stored.preset,
      setPreset,
      setCustomRange,
    };
  }, [stored, setPreset, setCustomRange]);

  return <DateRangeContext.Provider value={value}>{children}</DateRangeContext.Provider>;
}

export function useDateRange(): DateRangeContextValue {
  const context = useContext(DateRangeContext);
  if (!context) {
    throw new Error("useDateRange must be used inside <DateRangeProvider>");
  }
  return context;
}
