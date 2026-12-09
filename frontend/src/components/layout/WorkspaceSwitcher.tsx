import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useWorkspaces } from "../../app/WorkspaceProvider";

/** Workspace switcher: real data from /api/v1/workspaces. */
export function WorkspaceSwitcher() {
  const { workspaces, current, status, switchTo } = useWorkspaces();
  const [open, setOpen] = useState(false);

  if (status === "loading" && workspaces.length === 0) {
    return <span className="text-xs text-gray-400">Loading workspaces…</span>;
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-2 rounded border border-gray-200 px-2.5 py-1.5 text-sm text-gray-700 hover:bg-gray-50"
        aria-haspopup="menu"
        aria-expanded={open}
        data-testid="workspace-switcher"
      >
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
            current?.business_model === "b2b"
              ? "bg-accent-50 text-accent-700"
              : "bg-success-50 text-success-600"
          }`}
        >
          {current?.business_model ?? "—"}
        </span>
        <span className="max-w-40 truncate font-medium">{current?.name ?? "No workspace"}</span>
        <ChevronsUpDown className="h-3.5 w-3.5 text-gray-400" aria-hidden="true" />
      </button>

      {open ? (
        <>
          <button
            type="button"
            className="fixed inset-0 z-10 cursor-default"
            aria-label="Close workspace menu"
            onClick={() => setOpen(false)}
          />
          <div
            role="menu"
            className="absolute left-0 top-full z-20 mt-1 w-64 rounded border border-gray-200 bg-white py-1 shadow-lg"
          >
            <p className="px-3 py-1.5 text-[11px] font-medium uppercase tracking-wide text-gray-400">
              Workspaces
            </p>
            {workspaces.map((workspace) => (
              <button
                key={workspace.id}
                type="button"
                role="menuitem"
                onClick={() => {
                  switchTo(workspace.id);
                  setOpen(false);
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-gray-700 hover:bg-gray-50"
              >
                <span className="w-8 shrink-0 text-[10px] font-semibold uppercase text-gray-400">
                  {workspace.business_model}
                </span>
                <span className="flex-1 truncate">{workspace.name}</span>
                {workspace.id === current?.id ? (
                  <Check className="h-3.5 w-3.5 text-accent-600" aria-hidden="true" />
                ) : null}
              </button>
            ))}
            <Link
              to="/workspaces/new"
              onClick={() => setOpen(false)}
              className="mt-1 flex items-center gap-2 border-t border-gray-100 px-3 py-2 text-sm text-accent-600 hover:bg-gray-50"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              New workspace
            </Link>
          </div>
        </>
      ) : null}
    </div>
  );
}
