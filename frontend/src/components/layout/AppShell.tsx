import { Outlet } from "react-router-dom";
import { StatusIndicator } from "../common/StatusIndicator";
import { Sidebar } from "./Sidebar";
import { UserMenu } from "./UserMenu";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";

/**
 * Application chrome: sidebar navigation, top bar (workspace switcher, global
 * filter slot, backend status, user menu) and the routed module content.
 */
export function AppShell() {
  return (
    <div className="flex h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-gray-200 bg-white px-5">
          <WorkspaceSwitcher />
          {/* Global date selector slot - implemented in Phase 3. */}
          <div
            className="hidden items-center rounded border border-gray-200 px-2.5 py-1.5 text-xs text-gray-400 sm:flex"
            title="Global date range arrives with the shared analytics engine (Phase 3)"
          >
            Date range
            <span className="ml-2 font-medium text-gray-300">—</span>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <StatusIndicator />
            <UserMenu />
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto px-5 py-6">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
