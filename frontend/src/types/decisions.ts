/** Wire types for the Decision Intelligence endpoints (Phase 10). */

export type RecommendationStatus =
  "detected" | "reviewed" | "accepted" | "rejected" | "implemented" | "outcome_measured";

export type Priority = "low" | "medium" | "high" | "critical";

/** A metric that triggered the rule; `reference` is whatever the rule compared
 * against and `change` is the delta or z-score (null = not defined). */
export interface SupportingMetric {
  name: string;
  value: number | null;
  reference: number | null;
  change: number | null;
  note: string;
}

export interface RuleEvidence {
  rule: string;
  metric: string | null;
  range: { from: string; to: string };
  facts: Record<string, unknown>;
}

export interface Outcome {
  id: number;
  was_useful: boolean | null;
  metric_name: string;
  metric_before: number | null;
  metric_after: number | null;
  delta: number | null;
  notes: string;
  measured_at: string;
}

export interface Recommendation {
  id: number;
  title: string;
  problem_detected: string;
  supporting_metrics: SupportingMetric[];
  evidence: RuleEvidence;
  impact_estimate: string;
  /** Evidence strength of the rule (0..1), not a success probability. */
  confidence: number | null;
  suggested_action: string;
  priority: Priority;
  source_module: string;
  status: RecommendationStatus;
  detected_at: string;
  resolved_at: string | null;
  outcomes: Outcome[];
  allowed_transitions: RecommendationStatus[];
}

export interface RecommendationList {
  items: Recommendation[];
  total: number;
  statuses: Record<RecommendationStatus, number>;
  priorities: Record<Priority, number>;
  note: string;
}

export interface ScanResult {
  created: Recommendation[];
  created_count: number;
  skipped_count: number;
  rules: string[];
  note: string;
}

export interface DecisionSummary {
  total: number;
  statuses: Record<RecommendationStatus, number>;
  priorities: Record<Priority, number>;
  outcomes_recorded: number;
  rated: number;
  useful: number;
  /** null when no outcome has been explicitly rated — never a guessed 0 %. */
  usefulness_rate: number | null;
  /** mean of after − before where both were recorded; null otherwise. */
  avg_metric_delta: number | null;
  note: string;
}

export interface OutcomeInput {
  was_useful: boolean | null;
  metric_name?: string;
  metric_before?: number | null;
  metric_after?: number | null;
  notes?: string;
}
