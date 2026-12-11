import { api } from "./api";
import type { RangeParams } from "./analytics";
import type {
  CompetitorList,
  FeatureGapList,
  Review,
  ReviewInput,
  SentimentReport,
} from "../types/market";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** Competitor profiles with products, feature matrix and latest prices. */
export function fetchCompetitors(workspaceId: number): Promise<CompetitorList> {
  return api.get<CompetitorList>(`${base(workspaceId)}/competitors`);
}

/** Features competitors ship that we do not, scored by opportunity. */
export function fetchFeatureGaps(workspaceId: number): Promise<FeatureGapList> {
  return api.get<FeatureGapList>(`${base(workspaceId)}/feature-gaps`);
}

/** Locally computed sentiment: scores, labels, themes, recent reviews. */
export function fetchSentiment(
  workspaceId: number,
  params: RangeParams = {},
): Promise<SentimentReport> {
  return api.get<SentimentReport>(`${base(workspaceId)}/sentiment${suffix(params)}`);
}

/** Analyse a review on-prem (POST /reviews) and return the stored result. */
export function createReview(workspaceId: number, input: ReviewInput): Promise<Review> {
  return api.post<Review>(`${base(workspaceId)}/reviews`, input);
}
