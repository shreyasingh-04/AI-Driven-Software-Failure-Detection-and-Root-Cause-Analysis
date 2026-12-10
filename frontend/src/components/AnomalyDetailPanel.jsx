import { formatNumber, formatTimestamp } from "../utils/formatters";

export function AnomalyDetailPanel({ anomaly }) {
  if (!anomaly) {
    return (
      <section className="card">
        <h2 className="card-title">Anomaly Details</h2>
        <p className="muted" style={{ margin: 0 }}>
          Select a detected anomaly window to inspect its feature values and missing-signal notes.
        </p>
      </section>
    );
  }

  const featureEntries = Object.entries(anomaly.feature_context || {});
  const missingFeatures = anomaly.missing_features || [];

  return (
    <section className="card">
      <div className="section-header">
        <h2 className="card-title" style={{ marginBottom: 0 }}>
          Anomaly Details: <code>{anomaly.anomaly_id}</code>
        </h2>
        <span className="badge badge-err">
          Score: {formatNumber(anomaly.anomaly_score)}
        </span>
      </div>

      <div className="detail-meta">
        <div>
          <span className="muted">Service:</span> <strong>{anomaly.service_id}</strong>
        </div>
        <div>
          <span className="muted">Detector:</span> <code>{anomaly.detector_name}</code>
        </div>
        <div>
          <span className="muted">Interval:</span> {formatTimestamp(anomaly.start_time)} →{" "}
          {formatTimestamp(anomaly.end_time)}
        </div>
      </div>

      {missingFeatures.length > 0 ? (
        <div className="warn-box">
          <strong>Missing features in this window:</strong>{" "}
          {missingFeatures.join(", ")}
        </div>
      ) : null}

      <h3 className="chart-subtitle" style={{ marginTop: "14px" }}>
        Observed Feature Context
      </h3>
      {featureEntries.length === 0 ? (
        <p className="muted">No numeric feature context recorded.</p>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Feature</th>
                <th>Observed Value</th>
              </tr>
            </thead>
            <tbody>
              {featureEntries.map(([key, val]) => (
                <tr key={key}>
                  <td>
                    <code>{key}</code>
                  </td>
                  <td>{val === null ? <span className="muted">NaN (unavailable)</span> : formatNumber(val)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
