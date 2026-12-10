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

export function formatNumber(value, digits = 3) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return Number(value).toFixed(digits);
}

export function formatPercent(ratio) {
  if (ratio === null || ratio === undefined || Number.isNaN(Number(ratio))) {
    return "—";
  }
  return `${(Number(ratio) * 100).toFixed(1)}%`;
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
