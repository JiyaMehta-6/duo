import { AlertCircle, Inbox, Loader2 } from "lucide-react";

/** Standard loading state used across every module. */
export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div
      className="flex items-center gap-2 rounded border border-gray-200 bg-white px-4 py-8 text-sm text-gray-500"
      role="status"
    >
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      {label}
    </div>
  );
}

/** Standard error state: message plus a retry action. */
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      className="rounded border border-danger-600/25 bg-danger-50 px-4 py-4 text-sm text-danger-600"
      role="alert"
    >
      <div className="flex items-start gap-2">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div>
          <p className="font-medium">Something went wrong</p>
          <p className="mt-0.5 text-danger-600/80">{message}</p>
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="ml-6 mt-3 rounded border border-danger-600/30 bg-white px-3 py-1.5 text-xs font-medium hover:bg-danger-50"
        >
          Try again
        </button>
      ) : null}
    </div>
  );
}

/** Standard empty state. */
export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="rounded border border-gray-200 bg-white px-4 py-8 text-center">
      <Inbox className="mx-auto h-5 w-5 text-gray-400" aria-hidden="true" />
      <p className="mt-2 text-sm font-medium text-gray-700">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-gray-500">{description}</p>
    </div>
  );
}
