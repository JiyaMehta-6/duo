import { api } from "./api";
import type { RangeParams } from "./analytics";
import type { Engagement, FeatureAdoption, Funnel, ProductRetention } from "../types/product";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** DAU/WAU/MAU, engagement and activation rates for the range. */
export function fetchEngagement(
  workspaceId: number,
  params: RangeParams = {},
): Promise<Engagement> {
  return api.get<Engagement>(`${base(workspaceId)}/engagement${suffix(params)}`);
}

/** Ordered conversion funnel; omit `steps` for the model default. */
export function fetchFunnel(
  workspaceId: number,
  params: RangeParams & { steps?: string } = {},
): Promise<Funnel> {
  const query = new URLSearchParams(suffix(params).replace(/^\?/, ""));
  if (params.steps) query.set("steps", params.steps);
  const text = query.toString();
  return api.get<Funnel>(`${base(workspaceId)}/funnel${text ? `?${text}` : ""}`);
}

/** Feature usage per feature with adoption rates (B2B). */
export function fetchFeatureAdoption(
  workspaceId: number,
  params: RangeParams = {},
): Promise<FeatureAdoption> {
  return api.get<FeatureAdoption>(`${base(workspaceId)}/feature-adoption${suffix(params)}`);
}

/** Weekly event-based retention plus session statistics. */
export function fetchProductRetention(
  workspaceId: number,
  params: RangeParams = {},
): Promise<ProductRetention> {
  return api.get<ProductRetention>(`${base(workspaceId)}/retention${suffix(params)}`);
}
