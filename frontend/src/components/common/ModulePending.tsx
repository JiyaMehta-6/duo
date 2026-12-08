import { Construction } from "lucide-react";

/**
 * Honest placeholder for modules that are not implemented yet.
 *
 * It never pretends to be functional: it states which phase delivers the
 * module and which data sources it will consume.
 */
export function ModulePending({
  moduleName,
  phase,
  deliverables,
}: {
  moduleName: string;
  phase: number;
  deliverables: string[];
}) {
  return (
    <section
      className="rounded border border-dashed border-gray-300 bg-white p-6"
      data-testid="module-pending"
    >
      <div className="flex items-center gap-2 text-sm font-medium text-gray-700">
        <Construction className="h-4 w-4 text-warning-600" aria-hidden="true" />
        {moduleName} is scheduled for Phase {phase}
      </div>
      <p className="mt-2 max-w-2xl text-sm text-gray-500">
        This module is intentionally not rendered yet - no placeholder charts or fake data are
        shown. It will be implemented in Phase {phase} of the roadmap and will read exclusively from
        the shared analytics engine.
      </p>
      <ul className="mt-4 grid gap-1.5 text-sm text-gray-600 sm:grid-cols-2">
        {deliverables.map((item) => (
          <li key={item} className="flex items-start gap-2">
            <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-gray-400" aria-hidden="true" />
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}
