import { api } from "./api";
import type { RangeParams } from "./analytics";
import type {
  AccountHealthReport,
  CohortReport,
  CustomerValue,
  RfmReport,
} from "../types/customers";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** RFM scores and segment distribution for buyers in the range (B2C). */
export function fetchRfm(
  workspaceId: number,
  params: RangeParams & { limit?: number } = {},
): Promise<RfmReport> {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  if (params.limit) query.set("limit", String(params.limit));
  const text = query.toString();
  return api.get<RfmReport>(`${base(workspaceId)}/rfm${text ? `?${text}` : ""}`);
}

/** Monthly first-purchase cohorts with retention (B2C). */
export function fetchCohorts(workspaceId: number, params: RangeParams = {}): Promise<CohortReport> {
  return api.get<CohortReport>(`${base(workspaceId)}/cohorts${suffix(params)}`);
}

/** Historical value of the range's buyers, incl. the honest CAC gap (B2C). */
export function fetchCustomerValue(
  workspaceId: number,
  params: RangeParams = {},
): Promise<CustomerValue> {
  return api.get<CustomerValue>(`${base(workspaceId)}/customer-value${suffix(params)}`);
}

/** Per-account MRR, renewal and health labels (B2B). */
export function fetchAccountHealth(
  workspaceId: number,
  params: RangeParams = {},
): Promise<AccountHealthReport> {
  return api.get<AccountHealthReport>(`${base(workspaceId)}/account-health${suffix(params)}`);
}
