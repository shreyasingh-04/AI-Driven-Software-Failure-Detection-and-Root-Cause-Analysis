const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
    : null;

  if (!response.ok) {
    if (!body && response.status >= 500) {
      throw new Error(
        `Backend API is unreachable (HTTP ${response.status}). Ensure FastAPI (uvicorn) is running on port 8000, then click Refresh.`
      );
    }
    const detail = body?.detail || `Request failed with status ${response.status}`;
    throw new Error(detail);
  }

  return body;
}

export function fetchHealth() {
  return request("/api/health");
}

export function fetchDatasets() {
  return request("/api/datasets");
}

export function createDataset(payload) {
  return request("/api/datasets", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAnalysisRuns(datasetId = "") {
  const query = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
  return request(`/api/analysis-runs${query}`);
}

export function createAnalysisRun(payload) {
  return request("/api/analysis-runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchRunDetail(runId) {
  return request(`/api/analysis-runs/${encodeURIComponent(runId)}`);
}

export function fetchRunAnomalies(runId, serviceId = "") {
  const query = serviceId ? `?service_id=${encodeURIComponent(serviceId)}` : "";
  return request(`/api/analysis-runs/${encodeURIComponent(runId)}/anomalies${query}`);
}

export function fetchRunRca(runId) {
  return request(`/api/analysis-runs/${encodeURIComponent(runId)}/rca`);
}

export function fetchRunQuality(runId) {
  return request(`/api/analysis-runs/${encodeURIComponent(runId)}/quality`);
}

export function fetchRunTimeline(runId, serviceId = "") {
  const query = serviceId ? `?service_id=${encodeURIComponent(serviceId)}` : "";
  return request(`/api/analysis-runs/${encodeURIComponent(runId)}/timeline${query}`);
}
