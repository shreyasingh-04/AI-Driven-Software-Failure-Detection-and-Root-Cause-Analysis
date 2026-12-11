import {
  formatCompactNumber,
  formatDetectorName,
  formatMetricName,
  formatNumber,
  formatServiceName,
  formatTimestamp,
} from "../utils/formatters";

export function AlertDetails({ alert }) {
  if (!alert) {
    return (
      <section className="card">
        <h2 className="card-title">Alert Details</h2>
        <p className="muted" style={{ margin: 0 }}>
          Pick an alert to inspect what measurements looked unusual.
        </p>
      </section>
    );
  }

  const featureEntries = Object.entries(alert.feature_context || {});
  const missingFeatures = alert.missing_features || [];

  return (
    <section className="card">
      <div className="row-between">
        <h2 className="card-title" style={{ marginBottom: 0 }}>
          Alert Snapshot
        </h2>
        <span className="badge badge-err">
          Score: {formatNumber(alert.anomaly_score)}
        </span>
      </div>

      <div className="meta-list">
        <div>
          <span className="muted">Service:</span>{" "}
          <strong>{formatServiceName(alert.service_id)}</strong>
        </div>
        <div>
          <span className="muted">Mode:</span>{" "}
          {formatDetectorName(alert.detector_name)}
        </div>
        <div>
          <span className="muted">Time:</span> {formatTimestamp(alert.start_time)} →{" "}
          {formatShort(alert.end_time)}
        </div>
      </div>

      {missingFeatures.length > 0 ? (
        <div className="warn-box">
          <strong>Missing data in this window:</strong>{" "}
          {missingFeatures.map(formatMetricName).join(", ")}
        </div>
      ) : null}

      <h3 className="sub-title">Recorded Measurements</h3>
      {featureEntries.length === 0 ? (
        <p className="muted">No measurements recorded.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Measurement</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {featureEntries.map(([key, val]) => (
                <tr key={key}>
                  <td>{formatMetricName(key)}</td>
                  <td>
                    {val === null ? (
                      <span className="muted">Unavailable</span>
                    ) : (
                      formatCompactNumber(val)
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function formatShort(value) {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleTimeString();
}
