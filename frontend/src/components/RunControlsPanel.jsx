import { useEffect, useState } from "react";

export function RunControlsPanel({ datasets, running, onRunAnalysis }) {
  const [datasetId, setDatasetId] = useState("");
  const [detectorName, setDetectorName] = useState("baseline_zscore");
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
    await onRunAnalysis({
      dataset_id: datasetId,
      detector_name: detectorName,
      window_seconds: Number(windowSeconds) || 60,
      configuration: {},
    });
  }

  return (
    <form className="topbar-controls" onSubmit={handleSubmit}>
      <label className="topbar-field topbar-field-wide">
        <span>Dataset / Failure Case</span>
        <select
          value={datasetId}
          onChange={(e) => setDatasetId(e.target.value)}
          disabled={running || datasets.length === 0}
        >
          {datasets.length === 0 ? (
            <option value="">No datasets available</option>
          ) : (
            datasets.map((ds) => (
              <option key={ds.id} value={ds.id}>
                {ds.name}
              </option>
            ))
          )}
        </select>
      </label>

      <label className="topbar-field">
        <span>Detector</span>
        <select
          value={detectorName}
          onChange={(e) => setDetectorName(e.target.value)}
          disabled={running}
        >
          <option value="baseline_zscore">Baseline Z-Score</option>
          <option value="isolation_forest">Isolation Forest</option>
        </select>
      </label>

      <label className="topbar-field">
        <span>Window</span>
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
        className="btn-primary"
        disabled={running || datasets.length === 0}
      >
        {running ? "Running Pipeline..." : "Run Analysis"}
      </button>
    </form>
  );
}
