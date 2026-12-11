export function formatTimestamp(value) {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return date.toLocaleString();
}

export function formatShortTime(value) {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return Number(value).toFixed(digits);
}

export function formatPercent(ratio, digits = 0) {
  if (ratio === null || ratio === undefined || Number.isNaN(Number(ratio))) {
    return "—";
  }
  return `${(Number(ratio) * 100).toFixed(digits)}%`;
}

export function formatMissingSignalLabel(key) {
  const labels = {
    metrics: "Metrics File (Empty Cells)",
    logs: "Logs File (Empty Cells)",
    traces: "Traces File (Empty Cells)",
    aligned_metrics_windows: "Time Windows Missing Metrics",
    aligned_logs_windows: "Time Windows Missing Logs",
    aligned_traces_windows: "Time Windows Missing Traces",
    feature_df_cells: "Overall Missing Data in Analysis",
  };
  return labels[key] || String(key).replace(/_/g, " ");
}

const SERVICE_LABELS = {
  adservice: "Ad Service",
  cartservice: "Cart Service",
  checkoutservice: "Checkout Service",
  currencyservice: "Currency Service",
  emailservice: "Email Service",
  frontend: "Frontend",
  "frontend-external": "Frontend (External)",
  frontendservice: "Frontend",
  paymentservice: "Payment Service",
  productcatalogservice: "Product Catalog",
  recommendationservice: "Recommendation Service",
  redis: "Redis Cache",
  shippingservice: "Shipping Service",
};

const FAULT_LABELS = {
  cpu: "High CPU",
  mem: "High Memory",
  disk: "Disk Slowdown",
  delay: "Network Delay",
  loss: "Packet Loss",
  socket: "Connection Exhaustion",
};

export function formatServiceName(serviceId) {
  if (!serviceId) {
    return "Unknown";
  }
  const key = String(serviceId).toLowerCase();
  if (SERVICE_LABELS[key]) {
    return SERVICE_LABELS[key];
  }
  return String(serviceId)
    .replace(/[-_]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatCaseName(rawNameOrId) {
  if (!rawNameOrId) {
    return "Unknown Case";
  }
  const tail = String(rawNameOrId).split("/").pop().trim();
  const match = tail.match(/^re\d+[a-z]+_([a-z0-9-]+)_([a-z0-9]+)_(\d+)$/i);
  if (!match) {
    return String(rawNameOrId);
  }
  const [, service, fault, rep] = match;
  const svcLabel = formatServiceName(service);
  const faultLabel = FAULT_LABELS[fault.toLowerCase()] || fault.toUpperCase();
  return `${svcLabel} — ${faultLabel} (#${rep})`;
}

export function formatDetectorName(detector) {
  if (detector === "baseline_zscore") {
    return "Baseline Z-Score";
  }
  if (detector === "isolation_forest") {
    return "Isolation Forest";
  }
  return detector || "Baseline Z-Score";
}

export function formatCompactNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  const num = Number(value);
  const abs = Math.abs(num);
  if (abs >= 1e9) {
    return `${(num / 1e9).toFixed(2)}B`;
  }
  if (abs >= 1e6) {
    return `${(num / 1e6).toFixed(1)}M`;
  }
  if (abs >= 1e3) {
    return `${(num / 1e3).toFixed(1)}K`;
  }
  if (abs > 0 && abs < 0.01) {
    return num.toFixed(4);
  }
  return num.toFixed(2);
}

export function formatMetricName(metricKey) {
  if (!metricKey) {
    return "—";
  }
  const exact = {
    log_count: "Total Logs",
    log_error_keyword_count: "Error Logs",
    log_warning_keyword_count: "Warning Logs",
    trace_span_count: "Trace Requests",
    trace_duration_mean: "Request Duration (Avg)",
    trace_duration_max: "Request Duration (Peak)",
    trace_error_status_count: "Failed Traces",
  };
  if (exact[metricKey]) {
    return exact[metricKey];
  }
  const m = String(metricKey).match(/^metric_(.+)_(mean|max|min|median|std)$/);
  if (!m) {
    return String(metricKey).replace(/_/g, " ");
  }
  const [, base, agg] = m;
  const baseLabels = {
    cpu: "CPU Usage",
    mem: "Memory Usage",
    diskio: "Disk I/O",
    socket: "Open Connections",
    workload: "Request Traffic",
    error: "HTTP Errors",
    latency_50: "Median Response Time",
    latency_90: "Slowest 10% Response Time",
  };
  const aggLabels = {
    mean: "Avg",
    max: "Peak",
    min: "Min",
    median: "Median",
    std: "Spread",
  };
  const niceBase =
    baseLabels[base] ||
    base.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
  return `${niceBase} (${aggLabels[agg] || agg})`;
}

export function formatStatusLabel(status) {
  switch (status) {
    case "ok":
      return "Online";
    case "connected":
      return "Ready";
    case "completed":
      return "Done";
    case "running":
      return "Running";
    case "pending":
      return "Waiting";
    case "failed":
      return "Failed";
    default:
      return status || "Unknown";
  }
}

export function statusBadgeClass(status) {
  switch (status) {
    case "ok":
    case "connected":
    case "completed":
      return "badge badge-ok";
    case "pending":
    case "running":
      return "badge badge-warn";
    case "failed":
    case "degraded":
    case "unreachable":
      return "badge badge-err";
    default:
      return "badge badge-neutral";
  }
}
