import { api } from "./api";
import type { RangeParams } from "./analytics";
import type {
  DecisionSummary,
  OutcomeInput,
  Recommendation,
  RecommendationList,
  RecommendationStatus,
  ScanResult,
} from "../types/decisions";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}/decisions`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function fetchRecommendations(
  workspaceId: number,
  filters: { status?: string; priority?: string } = {},
): Promise<RecommendationList> {
  const query = new URLSearchParams();
  if (filters.status) query.set("status", filters.status);
  if (filters.priority) query.set("priority", filters.priority);
  const text = query.toString();
  return api.get<RecommendationList>(
    `${base(workspaceId)}/recommendations${text ? `?${text}` : ""}`,
  );
}

export function fetchDecisionSummary(workspaceId: number): Promise<DecisionSummary> {
  return api.get<DecisionSummary>(`${base(workspaceId)}/summary`);
}

/** Run the four local rules over the range; the server skips rules whose
 * recommendation is still open (idempotent scan). */
export function scanDecisions(workspaceId: number, range: RangeParams): Promise<ScanResult> {
  return api.post<ScanResult>(`${base(workspaceId)}/scan${suffix(range)}`);
}

export function transitionRecommendation(
  workspaceId: number,
  recommendationId: number,
  status: RecommendationStatus,
): Promise<Recommendation> {
  return api.patch<Recommendation>(`${base(workspaceId)}/recommendations/${recommendationId}`, {
    status,
  });
}

export function recordOutcome(
  workspaceId: number,
  recommendationId: number,
  input: OutcomeInput,
): Promise<Recommendation> {
  return api.post<Recommendation>(
    `${base(workspaceId)}/recommendations/${recommendationId}/outcomes`,
    input,
  );
}
