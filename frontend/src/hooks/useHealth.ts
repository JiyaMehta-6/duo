import { useQuery } from "@tanstack/react-query";
import { fetchDatabaseHealth, fetchHealth } from "../services/health";

/** Service liveness, polled so the status indicator stays truthful. */
export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
    retry: 1,
  });
}

/** Database readiness (latency + engine). */
export function useDatabaseHealth() {
  return useQuery({
    queryKey: ["health", "db"],
    queryFn: fetchDatabaseHealth,
    refetchInterval: 30_000,
    retry: 1,
  });
}
