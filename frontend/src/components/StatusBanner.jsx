import { statusBadgeClass } from "../utils/formatters";

export function StatusBanner({ health, loading, onRefresh }) {
  return (
    <section className="card" aria-label="Backend connectivity status">
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
        }}
      >
        <div>
          <h2 className="card-title" style={{ marginBottom: "6px" }}>
            System Connectivity
          </h2>
          {loading && !health ? (
            <span className="muted">Checking FastAPI health endpoint...</span>
          ) : health ? (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "10px", alignItems: "center" }}>
              <span className={statusBadgeClass(health.status)}>
                API: {health.status}
              </span>
              <span className={statusBadgeClass(health.database)}>
                SQLite: {health.database}
              </span>
              <span className="muted">
                {health.app_name} v{health.version} ({health.environment})
              </span>
            </div>
          ) : (
            <span className="badge badge-err">Backend unreachable</span>
          )}
        </div>
        <button
          type="button"
          className="secondary"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>
    </section>
  );
}
