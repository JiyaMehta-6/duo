import { api } from "./api";
import type { RangeParams } from "./analytics";
import type {
  AnomalyReport,
  ChurnReport,
  Forecast,
  ModelDetail,
  ModelList,
  TrainInput,
} from "../types/predictive";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

function suffix(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** Trend fitted on the range with time-aware holdout error. */
export function fetchForecast(
  workspaceId: number,
  params: RangeParams & { horizon?: number } = {},
): Promise<Forecast> {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  if (params.horizon) query.set("horizon", String(params.horizon));
  const text = query.toString();
  return api.get<Forecast>(`${base(workspaceId)}/forecast${text ? `?${text}` : ""}`);
}

/** Modified z-score anomaly report for a metric over the range. */
export function fetchAnomalies(
  workspaceId: number,
  params: RangeParams = {},
): Promise<AnomalyReport> {
  return api.get<AnomalyReport>(`${base(workspaceId)}/anomalies${suffix(params)}`);
}

/** Per-buyer churn risk with components and a CLV estimate (B2C). */
export function fetchChurnRisk(
  workspaceId: number,
  params: RangeParams = {},
): Promise<ChurnReport> {
  return api.get<ChurnReport>(`${base(workspaceId)}/churn-risk${suffix(params)}`);
}

/** Model registry with run history. */
export function fetchModels(workspaceId: number): Promise<ModelList> {
  return api.get<ModelList>(`${base(workspaceId)}/models`);
}

/** One model: runs plus the latest run's persisted predictions. */
export function fetchModel(workspaceId: number, modelKey: string): Promise<ModelDetail> {
  return api.get<ModelDetail>(`${base(workspaceId)}/models/${modelKey}`);
}

/** Run a local training job (persists a versioned run + predictions). */
export function trainModel(
  workspaceId: number,
  modelKey: string,
  input: TrainInput = {},
): Promise<ModelDetail> {
  return api.post<ModelDetail>(`${base(workspaceId)}/models/${modelKey}/train`, input);
}
