import { useEffect, useState } from "react";
import { formatTimestamp, statusBadgeClass } from "../utils/formatters";

export function RunHistoryPanel({ datasets, runs, submitting, onCreateRun }) {
  const [datasetId, setDatasetId] = useState("");
  const [detectorName, setDetectorName] = useState("baseline_zscore");
  const [windowSize, setWindowSize] = useState("1min");

  useEffect(() => {
    if (!datasetId && datasets.length > 0) {
      setDatasetId(datasets[0].id);
    }
  }, [datasets, datasetId]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!datasetId) {
      return;
    }
    await onCreateRun({
      dataset_id: datasetId,
      detector_name: detectorName,
      configuration: { window_size: windowSize },
    });
  }

  return (
    <section className="card">
      <h2 className="card-title">Analysis Runs (SQLite Persistence)</h2>
      <form className="form-grid" onSubmit={handleSubmit}>
        <label>
          Target Dataset
          <select
            value={datasetId}
            onChange={(e) => setDatasetId(e.target.value)}
            disabled={datasets.length === 0}
          >
            {datasets.length === 0 ? (
              <option value="">Register a dataset first</option>
            ) : (
              datasets.map((ds) => (
                <option key={ds.id} value={ds.id}>
                  {ds.name} ({ds.id})
                </option>
              ))
            )}
          </select>
        </label>
        <label>
          Detector
          <select
            value={detectorName}
            onChange={(e) => setDetectorName(e.target.value)}
          >
            <option value="baseline_zscore">Statistical Baseline (Z-Score)</option>
            <option value="isolation_forest">Isolation Forest</option>
          </select>
        </label>
        <label>
          Window Size
          <input
            type="text"
            value={windowSize}
            onChange={(e) => setWindowSize(e.target.value)}
          />
        </label>
        <button type="submit" disabled={submitting || datasets.length === 0}>
          {submitting ? "Creating..." : "Create Run Record"}
        </button>
      </form>

      <p className="muted" style={{ marginTop: 0 }}>
        Runs are currently stored as <code>pending</code> records until the ingestion, detection, and RCA pipeline modules are connected.
      </p>

      {runs.length === 0 ? (
        <p className="muted">No analysis runs recorded yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Run ID</th>
              <th>Dataset</th>
              <th>Detector</th>
              <th>Status</th>
              <th>Started</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id}>
                <td><code>{run.id}</code></td>
                <td><code>{run.dataset_id}</code></td>
                <td>{run.detector_name}</td>
                <td>
                  <span className={statusBadgeClass(run.status)}>
                    {run.status}
                  </span>
                </td>
                <td>{formatTimestamp(run.started_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
