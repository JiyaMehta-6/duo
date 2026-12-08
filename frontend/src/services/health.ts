import { api } from "./api";
import type { DatabaseHealthResponse, HealthResponse } from "../types/health";

export function fetchHealth(): Promise<HealthResponse> {
  return api.get<HealthResponse>("/api/v1/health");
}

export function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  return api.get<DatabaseHealthResponse>("/api/v1/health/db");
}
