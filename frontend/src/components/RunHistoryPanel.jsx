import { formatTimestamp, statusBadgeClass } from "../utils/formatters";

export function RunHistoryPanel({ runs, selectedRunId, onSelectRun }) {
  return (
    <section className="card">
      <div className="section-header" style={{ marginBottom: "14px" }}>
        <div>
          <h2 className="card-title" style={{ marginBottom: "4px" }}>
            Analysis History ({runs.length})
          </h2>
          <p className="muted" style={{ margin: 0 }}>
            Persisted analysis runs stored in SQLite. Open any run to inspect its overview, timeline, RCA, and quality report.
          </p>
        </div>
      </div>

      {runs.length === 0 ? (
        <p className="muted" style={{ margin: 0 }}>
          No analysis runs recorded in SQLite yet.
        </p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Case / Dataset</th>
                <th>Detector</th>
                <th>Status</th>
                <th>Anomalies</th>
                <th>Started</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const isSelected = run.id === selectedRunId;
                return (
                  <tr
                    key={run.id}
                    className={isSelected ? "selected-row" : ""}
                  >
                    <td>
                      <code>{run.id}</code>
                    </td>
                    <td>{run.case_id || run.dataset_id}</td>
                    <td>
                      <code>{run.detector_name}</code>
                    </td>
                    <td>
                      <span className={statusBadgeClass(run.status)}>
                        {run.status}
                      </span>
                    </td>
                    <td>{run.summary?.anomaly_count ?? "—"}</td>
                    <td>{formatTimestamp(run.started_at)}</td>
                    <td>
                      <button
                        type="button"
                        className={isSelected ? "btn-primary" : "secondary"}
                        onClick={() => onSelectRun(run.id)}
                      >
                        {isSelected ? "Viewing" : "Open Run"}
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
