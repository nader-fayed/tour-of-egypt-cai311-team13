/**
 * Typed REST client wrapping the FastAPI backend endpoints.
 * Unpacks JSON error details from HTTP 4xx/5xx responses into ApiError so UI
 * views can display exact validation messages from Pydantic or CSV parsing.
 */

import type {
  CompareAlgorithmsRequest,
  CompareAlgorithmsResponse,
  CompareBruteForceRequest,
  CompareBruteForceResponse,
  GeoJSONFeatureCollection,
  GovernorateListResponse,
  HealthResponse,
  TourGenerateRequest,
  TourGenerateResponse,
} from "../types/tour";

/** Error raised when a backend request returns a non-2xx HTTP status. */
export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** Execute fetch and parse JSON, falling back to HTTP status text on non-JSON errors. */
async function requestJson<T>(url: string, init: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let detail = response.statusText || `Request failed with status ${response.status}`;
    try {
      const errorBody = (await response.json()) as { detail?: unknown };
      if (typeof errorBody?.detail === "string" && errorBody.detail.trim().length > 0) {
        detail = errorBody.detail;
      }
    } catch {
      // Ignore non-JSON error bodies and keep fallback status text
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health", { method: "GET" });
}

export function fetchGovernorates(): Promise<GovernorateListResponse> {
  return requestJson<GovernorateListResponse>("/api/governorates", { method: "GET" });
}

export function uploadGovernoratesCsv(file: File): Promise<GovernorateListResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson<GovernorateListResponse>("/api/governorates/upload", {
    method: "POST",
    body: formData,
  });
}

export function resetGovernorates(): Promise<GovernorateListResponse> {
  return requestJson<GovernorateListResponse>("/api/governorates/reset", {
    method: "POST",
  });
}

export function fetchEgyptGeoJson(): Promise<GeoJSONFeatureCollection> {
  return requestJson<GeoJSONFeatureCollection>("/api/geodata/egypt", {
    method: "GET",
  });
}

export function generateTours(payload: TourGenerateRequest): Promise<TourGenerateResponse> {
  return requestJson<TourGenerateResponse>("/api/tours/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function compareAlgorithms(
  payload: CompareAlgorithmsRequest,
): Promise<CompareAlgorithmsResponse> {
  return requestJson<CompareAlgorithmsResponse>("/api/compare/algorithms", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function compareBruteForce(
  payload: CompareBruteForceRequest,
): Promise<CompareBruteForceResponse> {
  return requestJson<CompareBruteForceResponse>("/api/compare/brute-force", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
