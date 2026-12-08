import { NavLink } from "react-router-dom";
import { NAV_ITEMS } from "../../app/navigation";

/** Primary navigation. Always visible on desktop, collapsible on small screens. */
export function Sidebar() {
  return (
    <nav
      aria-label="Main navigation"
      className="flex h-full w-60 shrink-0 flex-col border-r border-gray-200 bg-white"
    >
      <div className="flex h-14 items-center gap-2 border-b border-gray-200 px-4">
        <span className="flex h-7 w-7 items-center justify-center rounded bg-accent-600 text-xs font-bold text-white">
          D
        </span>
        <span className="text-sm font-semibold tracking-tight text-gray-900">DUO</span>
        <span className="ml-auto text-[10px] font-medium uppercase tracking-wide text-gray-400">
          v0.1.0
        </span>
      </div>

      <ul className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {NAV_ITEMS.map((item) => (
          <li key={item.path}>
            <NavLink
              to={item.path}
              end={item.path === "/"}
              className={({ isActive }) =>
                [
                  "flex items-center gap-2.5 rounded px-2.5 py-2 text-sm transition-colors",
                  isActive
                    ? "bg-accent-50 font-medium text-accent-700"
                    : "text-gray-600 hover:bg-gray-50 hover:text-gray-900",
                ].join(" ")
              }
            >
              <item.icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="truncate">{item.label}</span>
            </NavLink>
          </li>
        ))}
      </ul>

      <div className="border-t border-gray-200 px-4 py-3 text-[11px] text-gray-400">
        Two markets. One intelligence.
      </div>
    </nav>
  );
}
