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
