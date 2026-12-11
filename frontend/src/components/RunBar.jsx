import { useEffect, useState } from "react";
import { formatCaseName } from "../utils/formatters";

export function RunBar({ datasets, running, onRun }) {
  const [datasetId, setDatasetId] = useState("");
  const [detector, setDetector] = useState("baseline_zscore");
  const [windowSeconds, setWindowSeconds] = useState("60");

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
    await onRun({
      dataset_id: datasetId,
      detector_name: detector,
      window_seconds: Number(windowSeconds) || 60,
      configuration: {},
    });
  }

  return (
    <form className="run-bar" onSubmit={handleSubmit}>
      <label className="run-field run-field-wide">
        <span>1. Choose System Scenario</span>
        <select
          value={datasetId}
          onChange={(e) => setDatasetId(e.target.value)}
          disabled={running || datasets.length === 0}
        >
          {datasets.length === 0 ? (
            <option value="">No scenarios found</option>
          ) : (
            datasets.map((ds) => (
              <option key={ds.id} value={ds.id}>
                {formatCaseName(ds.id)}
              </option>
            ))
          )}
        </select>
      </label>

      <label className="run-field">
        <span>2. Detection Mode</span>
        <select
          value={detector}
          onChange={(e) => setDetector(e.target.value)}
          disabled={running}
        >
          <option value="baseline_zscore">Baseline Z-Score</option>
          <option value="isolation_forest">Isolation Forest</option>
        </select>
      </label>

      <label className="run-field">
        <span>3. Time Window</span>
        <select
          value={windowSeconds}
          onChange={(e) => setWindowSeconds(e.target.value)}
          disabled={running}
        >
          <option value="30">30s</option>
          <option value="60">60s</option>
          <option value="120">120s</option>
        </select>
      </label>

      <button
        type="submit"
        className="btn-primary run-btn"
        disabled={running || datasets.length === 0}
      >
        {running ? "Running..." : "Run Analysis"}
      </button>
    </form>
  );
}
