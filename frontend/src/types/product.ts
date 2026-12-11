/** Wire types for the Product Intelligence endpoints (Phase 6). */

import type { DateRange } from "./analytics";
import type { CohortRow } from "./customers";

export interface Engagement {
  range: DateRange;
  events: number;
  active_subjects: number;
  total_subjects: number;
  avg_dau: number;
  peak_dau: number;
  wau: number;
  mau: number;
  stickiness: number | null;
  engagement_rate: number | null;
  signup_subjects: number;
  activated_subjects: number;
  activation_rate: number | null;
}

export interface FunnelStep {
  key: string;
  subjects: number;
  conversion: number | null;
  overall: number | null;
}

export interface Funnel {
  range: DateRange;
  steps: FunnelStep[];
}

export interface FeatureUsage {
  key: string;
  name: string;
  accounts: number;
  usage: number;
  adoption_rate: number | null;
}

export interface FeatureAdoption {
  range: DateRange;
  total_accounts: number;
  features: FeatureUsage[];
}

export interface SessionStats {
  sessions: number;
  events_per_session: number | null;
  sessions_per_subject: number | null;
}

export interface ProductRetention {
  range: DateRange;
  sessions: SessionStats;
  retention: CohortRow[];
}
