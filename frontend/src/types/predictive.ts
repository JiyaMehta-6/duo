/** Wire types for the Predictive Intelligence endpoints (Phase 8). */

import type { DateRange, MetricInfo } from "./analytics";

export interface ForecastPoint {
  period: string;
  value: number;
  lower: number;
  upper: number;
}

export interface Forecast {
  metric: MetricInfo;
  range: DateRange;
  granularity: string;
  horizon: number;
  history: { period: string; value: number | null }[];
  forecast: ForecastPoint[];
  fit: Record<string, number | null>;
  train_rows: number;
  test_rows: number;
  limitations: Record<string, unknown>;
}

export interface AnomalyPoint {
  period: string;
  value: number;
  z: number | null;
  flagged: boolean;
}

export interface AnomalyReport {
  metric: MetricInfo;
  range: DateRange;
  granularity: string;
  points: AnomalyPoint[];
  threshold: number;
  median: number;
  mad: number;
  anomalies: number;
}

export interface ChurnCustomer {
  customer_id: number;
  email: string;
  risk: number;
  label: "high" | "medium" | "low";
  components: Record<string, number>;
  orders: number;
  last_order_on: string | null;
  value: number;
  clv_estimate: number;
}

export interface ChurnReport {
  range: DateRange;
  customers_scored: number;
  high: number;
  medium: number;
  low: number;
  customers: ChurnCustomer[];
  note: string;
}

export interface ModelRun {
  id: number;
  version: number;
  status: string;
  metrics: Record<string, number>;
  limitations: Record<string, unknown>;
  train_rows: number;
  test_rows: number;
  validation_strategy: string;
  created_at: string;
}

export interface Model {
  id: number;
  model_key: string;
  display_name: string;
  task_type: string;
  target: string;
  algorithm: string;
  runs: ModelRun[];
}

export interface ModelList {
  models: Model[];
}

export interface Prediction {
  id: number;
  entity_type: string;
  entity_id: number;
  score: number | null;
  output: Record<string, unknown>;
  for_date: string | null;
}

export interface ModelDetail {
  model: Model;
  predictions: Prediction[];
}

export interface TrainInput {
  from?: string;
  to?: string;
  metric?: string;
  horizon?: number;
}
