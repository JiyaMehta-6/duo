import { useQuery } from "@tanstack/react-query";
import { useWorkspaces } from "../app/WorkspaceProvider";
import { fetchProfile } from "../services/workspaces";

/**
 * The active workspace's ISO currency code (from its business profile).
 * Returns null until loaded — callers fall back to plain numbers, never guess.
 * Shares the ["profile", workspaceId] cache with the Settings page.
 */
export function useCurrency(): string | null {
  const { current } = useWorkspaces();
  const profile = useQuery({
    queryKey: ["profile", current?.id],
    queryFn: () => {
      if (!current) throw new Error("No workspace selected");
      return fetchProfile(current.id);
    },
    enabled: current !== null,
    retry: 1,
  });
  return profile.data?.currency ?? null;
}
