import { CalendarRange } from "lucide-react";
import { useDateRange, type RangePreset } from "../../app/DateRangeProvider";

const PRESETS: { value: RangePreset; label: string }[] = [
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
  { value: "365d", label: "Last 12 months" },
  { value: "custom", label: "Custom…" },
];

/**
 * Global date-range selector in the top bar. Every analytics query reads the
 * range from `useDateRange`, so changing it here re-fetches all of them.
 */
export function DateRangeSelector() {
  const { from, to, preset, setPreset, setCustomRange } = useDateRange();

  return (
    <div className="hidden items-center gap-2 md:flex">
      <CalendarRange className="h-4 w-4 shrink-0 text-gray-400" aria-hidden="true" />
      <label htmlFor="date-range-preset" className="sr-only">
        Date range
      </label>
      <select
        id="date-range-preset"
        value={preset}
        onChange={(event) => setPreset(event.target.value as RangePreset)}
        className="rounded border border-gray-200 bg-white px-2 py-1.5 text-xs font-medium text-gray-700 focus:border-accent-500 focus:outline-none"
      >
        {PRESETS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>

      {preset === "custom" ? (
        <span className="flex items-center gap-1">
          <input
            type="date"
            aria-label="From date"
            value={from}
            max={to}
            onChange={(event) => setCustomRange({ from: event.target.value, to })}
            className="rounded border border-gray-200 px-1.5 py-1 text-xs text-gray-700 focus:border-accent-500 focus:outline-none"
          />
          <span className="text-xs text-gray-400" aria-hidden="true">
            –
          </span>
          <input
            type="date"
            aria-label="To date"
            value={to}
            min={from}
            onChange={(event) => setCustomRange({ from, to: event.target.value })}
            className="rounded border border-gray-200 px-1.5 py-1 text-xs text-gray-700 focus:border-accent-500 focus:outline-none"
          />
        </span>
      ) : (
        <span className="hidden text-xs tabular-nums text-gray-500 lg:inline">
          {from} – {to}
        </span>
      )}
    </div>
  );
}
