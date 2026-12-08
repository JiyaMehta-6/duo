/** Shared backend health payloads (mirrors backend/app/api/v1/health.py). */

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: string;
  database: string;
  latency_ms: number;
  timestamp: string;
}
