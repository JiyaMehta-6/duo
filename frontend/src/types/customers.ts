/** Wire types for the Customer Intelligence endpoints (Phase 5). */

import type { DateRange } from "./analytics";

export interface RfmCustomer {
  id: number;
  label: string;
  recency_days: number;
  frequency: number;
  monetary: number;
  r: number;
  f: number;
  m: number;
  segment: string;
}

export interface RfmSegment {
  key: string;
  label: string;
  customers: number;
  share: number;
}

export interface RfmReport {
  range: DateRange;
  total_buyers: number;
  customers: RfmCustomer[];
  segments: RfmSegment[];
}

export interface CohortCell {
  offset: number;
  active: number;
  retention: number;
}

export interface CohortRow {
  cohort: string;
  size: number;
  periods: CohortCell[];
}

export interface CohortReport {
  range: DateRange;
  cohorts: CohortRow[];
}

export interface CustomerValue {
  range: DateRange;
  paying_customers: number;
  new_customers: number;
  orders: number;
  revenue: number;
  revenue_per_customer: number | null;
  avg_orders_per_customer: number | null;
  repeat_rate: number | null;
  avg_lifespan_days: number | null;
  cac: number | null;
  note: string;
}

export type HealthLabel = "churned" | "trial" | "renewal_due" | "active";

export interface AccountHealth {
  id: number;
  name: string;
  segment: string;
  status: string;
  health: HealthLabel;
  mrr: number;
  seats: number;
  tenure_days: number | null;
  renewal_on: string | null;
  flags: string[];
}

export interface AccountHealthReport {
  range: DateRange;
  total_mrr: number;
  accounts: AccountHealth[];
}
