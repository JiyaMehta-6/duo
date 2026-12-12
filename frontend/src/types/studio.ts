/** Wire types for the Product Management Studio endpoints (Phase 9). */

export type Stage = "idea" | "planned" | "in_progress" | "released" | "retired";
export type Source = "manual" | "analytics" | "decision" | "market";

export interface Evidence {
  source: Source;
  ref: string;
  resolved: boolean;
  label: string | null;
  note: string;
}

export interface Rice {
  reach: number;
  impact: number;
  confidence: number;
  effort: number;
  score: number;
  formula: string;
}

export interface Story {
  id: number;
  feature_request_id: number;
  title: string;
  description: string;
  acceptance_criteria: string[];
  status: "todo" | "in_progress" | "done";
}

export interface Feature {
  id: number;
  title: string;
  description: string;
  source: Source;
  evidence: Evidence;
  status: string;
  priority: string;
  stage: Stage;
  rice: Rice;
  roadmap_id: number | null;
  roadmap_name: string | null;
  feature_key: string | null;
  released_on: string | null;
  stories: Story[];
  created_at: string;
}

export interface Backlog {
  items: Feature[];
  total: number;
  stages: Record<string, number>;
  formula: string;
}

export interface FeatureInput {
  title: string;
  description?: string;
  source?: Source;
  evidence_ref?: string;
  reach?: number;
  impact?: number;
  confidence?: number;
  effort?: number;
  roadmap_id?: number | null;
}

export interface StoryInput {
  title: string;
  description?: string;
  acceptance_criteria: string[];
  status?: Story["status"];
}

export interface Milestone {
  id: number;
  name: string;
  description: string;
  status: string;
  target_date: string | null;
  feature_count: number;
  total_rice: number;
  features: { id: number; title: string; stage: string; rice_score: number }[];
}

export interface Roadmap {
  milestones: Milestone[];
  unassigned_features: number;
}

export interface MatrixPoint {
  id: number;
  title: string;
  reach: number;
  impact: number;
  effort: number;
  score: number;
  stage: string;
  quadrant: string;
}

export interface Matrix {
  points: MatrixPoint[];
  median_effort: number;
  median_impact: number;
  note: string;
}

export interface ReleaseUsage {
  users: number;
  usage: number;
  adoption_rate: number | null;
  window_from: string;
  window_to: string;
}

export interface Release {
  feature_request_id: number;
  title: string;
  stage: string;
  feature_key: string | null;
  released_on: string | null;
  usage: ReleaseUsage | null;
  note: string;
}

export interface Releases {
  range: { from: string; to: string };
  releases: Release[];
  note: string;
}

export interface ExperimentResult {
  id: number;
  variant: string;
  sample_size: number;
  metric_value: number;
  conversion_rate: number;
  lift: number | null;
  p_value: number | null;
  is_significant: boolean;
  recorded_at: string;
}

export interface Experiment {
  id: number;
  name: string;
  hypothesis: string;
  primary_metric: string;
  status: string;
  started_on: string | null;
  ended_on: string | null;
  feature_request_id: number | null;
  results: ExperimentResult[];
  note: string;
}
