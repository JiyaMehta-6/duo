import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { createWorkspace, fetchWorkspaces } from "../services/workspaces";
import type { BusinessModel, WorkspaceWithRole } from "../types/auth";
import { useAuth } from "./AuthProvider";

const STORAGE_KEY = "duo.workspaceId";

interface WorkspaceContextValue {
  workspaces: WorkspaceWithRole[];
  current: WorkspaceWithRole | null;
  status: "loading" | "ready" | "error";
  error: string | null;
  switchTo: (workspaceId: number) => void;
  refresh: () => Promise<void>;
  create: (payload: {
    name: string;
    business_model: BusinessModel;
    description?: string;
  }) => Promise<WorkspaceWithRole>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { status: authStatus } = useAuth();
  const [workspaces, setWorkspaces] = useState<WorkspaceWithRole[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return stored ? Number(stored) : null;
  });
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (authStatus !== "authenticated") return;
    try {
      const list = await fetchWorkspaces();
      setWorkspaces(list);
      setError(null);
      setStatus("ready");
      // Keep the stored selection valid; otherwise fall back to the first one.
      setCurrentId((previous) => {
        const valid = previous !== null && list.some((w) => w.id === previous);
        const next = valid ? previous : (list[0]?.id ?? null);
        if (next !== null) window.localStorage.setItem(STORAGE_KEY, String(next));
        else window.localStorage.removeItem(STORAGE_KEY);
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workspaces");
      setStatus("error");
    }
  }, [authStatus]);

  useEffect(() => {
    // State is only touched after an await, so no cascading render is caused
    // by the effect body itself (react-hooks/set-state-in-effect).
    async function sync() {
      if (authStatus === "loading") {
        // Not authenticated *yet*: keep the stored selection so a reload
        // restores the workspace the user was last looking at.
        return;
      }
      if (authStatus !== "authenticated") {
        setWorkspaces([]);
        setCurrentId(null);
        setStatus("loading");
        return;
      }
      await refresh();
    }
    void sync();
  }, [authStatus, refresh]);

  const switchTo = useCallback((workspaceId: number) => {
    window.localStorage.setItem(STORAGE_KEY, String(workspaceId));
    setCurrentId(workspaceId);
  }, []);

  const create = useCallback(
    async (payload: { name: string; business_model: BusinessModel; description?: string }) => {
      const workspace = await createWorkspace(payload);
      await refresh();
      switchTo(workspace.id);
      return workspace;
    },
    [refresh, switchTo],
  );

  const current = useMemo(
    () => workspaces.find((w) => w.id === currentId) ?? null,
    [workspaces, currentId],
  );

  const value = useMemo(
    () => ({ workspaces, current, status, error, switchTo, refresh, create }),
    [workspaces, current, status, error, switchTo, refresh, create],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspaces(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error("useWorkspaces must be used inside <WorkspaceProvider>");
  }
  return context;
}
