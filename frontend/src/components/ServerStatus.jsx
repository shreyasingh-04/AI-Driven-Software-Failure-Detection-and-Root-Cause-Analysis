import { formatStatusLabel, statusBadgeClass } from "../utils/formatters";

export function ServerStatus({ health, loading, onRefresh }) {
  return (
    <div className="server-status" aria-label="Server status">
      {loading && !health ? (
        <span className="badge badge-neutral">Connecting...</span>
      ) : health ? (
        <>
          <span className={statusBadgeClass(health.status)}>
            Server: {formatStatusLabel(health.status)}
          </span>
          <span className={statusBadgeClass(health.database)}>
            Database: {formatStatusLabel(health.database)}
          </span>
        </>
      ) : (
        <span className="badge badge-err">Server Offline</span>
      )}
      <button
        type="button"
        className="btn-ghost"
        onClick={onRefresh}
        disabled={loading}
      >
        {loading ? "Checking..." : "Refresh"}
      </button>
    </div>
  );
}
