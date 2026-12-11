import type { CohortRow } from "../../types/customers";

/** Retention heatmap: one row per cohort, one column per period offset. */
export function CohortTable({ rows }: { rows: CohortRow[] }) {
  const maxOffset = Math.max(...rows.map((row) => row.periods.length - 1));
  return (
    <table className="w-full text-sm" data-testid="cohort-table">
      <thead>
        <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
          <th className="px-3 py-2 font-medium">Cohort</th>
          <th className="px-3 py-2 text-right font-medium">Size</th>
          {Array.from({ length: maxOffset + 1 }, (_, offset) => (
            <th key={offset} className="px-3 py-2 text-center font-medium">
              {offset === 0 ? "New" : `M${offset}`}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.cohort} className="border-t border-gray-50">
            <td className="px-3 py-2 tabular-nums text-gray-700">{row.cohort}</td>
            <td className="px-3 py-2 text-right tabular-nums text-gray-500">{row.size}</td>
            {row.periods.map((cell) => (
              <td key={cell.offset} className="px-3 py-2 text-center">
                <span
                  className="inline-block w-16 rounded px-1 py-1 text-xs font-medium tabular-nums"
                  style={{
                    backgroundColor: `rgba(79, 70, 229, ${0.08 + cell.retention * 0.55})`,
                    color: cell.retention >= 0.5 ? "#ffffff" : "#374151",
                  }}
                  title={`${cell.active} of ${row.size} active`}
                >
                  {(cell.retention * 100).toFixed(0)}%
                </span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
