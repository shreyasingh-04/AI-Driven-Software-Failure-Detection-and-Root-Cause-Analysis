import { statusBadgeClass } from "../utils/formatters";

export function StatusBanner({ health, loading, onRefresh }) {
  return (
    <div className="sidebar-status" aria-label="Backend connectivity status">
      <div className="sidebar-status-header">
        <span className="sidebar-status-label">System Status</span>
        <button
          type="button"
          className="btn-icon"
          onClick={onRefresh}
          disabled={loading}
          title="Refresh system status"
        >
          {loading ? "..." : "Refresh"}
        </button>
      </div>

      {loading && !health ? (
        <span className="sidebar-muted">Checking backend...</span>
      ) : health ? (
        <div className="sidebar-badges">
          <span className={statusBadgeClass(health.status)}>
            API: {health.status}
          </span>
          <span className={statusBadgeClass(health.database)}>
            SQLite: {health.database}
          </span>
        </div>
      ) : (
        <span className="badge badge-err">Backend unreachable</span>
      )}
    </div>
  );
}
