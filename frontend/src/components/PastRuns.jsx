import {
  formatCaseName,
  formatDetectorName,
  formatStatusLabel,
  formatTimestamp,
  statusBadgeClass,
} from "../utils/formatters";

export function PastRuns({ runs, selectedRunId, onSelectRun }) {
  return (
    <section className="card">
      <h2 className="card-title" style={{ marginBottom: "4px" }}>
        Past Checks ({runs.length})
      </h2>
      <p className="muted" style={{ marginTop: 0, marginBottom: "14px" }}>
        Previously saved system checks. Click <strong>Open</strong> to view any result.
      </p>

      {runs.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>
          No checks have been run yet.
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Alerts</th>
                <th>When</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const active = run.id === selectedRunId;
                return (
                  <tr key={run.id} className={active ? "row-active" : ""}>
                    <td>
                      <strong>{formatCaseName(run.case_id || run.dataset_id)}</strong>
                    </td>
                    <td>{formatDetectorName(run.detector_name)}</td>
                    <td>
                      <span className={statusBadgeClass(run.status)}>
                        {formatStatusLabel(run.status)}
                      </span>
                    </td>
                    <td>{run.summary?.anomaly_count ?? "—"}</td>
                    <td>{formatTimestamp(run.started_at)}</td>
                    <td>
                      <button
                        type="button"
                        className={active ? "btn-primary" : "btn-outline"}
                        onClick={() => onSelectRun(run.id)}
                      >
                        {active ? "Active" : "Open"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
