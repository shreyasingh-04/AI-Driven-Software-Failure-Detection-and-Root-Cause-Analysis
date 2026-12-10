import { formatNumber, formatTimestamp, statusBadgeClass } from "../utils/formatters";

export function OverviewCards({ runDetail, quality, rca, onNavigate }) {
  if (!runDetail) {
    return (
      <section className="card empty-state-card">
        <h2 className="card-title">Ready to Analyze Telemetry</h2>
        <p className="muted">
          Select a dataset or failure case in the top bar and click{" "}
          <strong>Run Analysis</strong> to execute ingestion, preprocessing,
          anomaly detection, and root cause ranking.
        </p>
      </section>
    );
  }

  const summary = runDetail.summary || {};
  const hypotheses = rca?.hypotheses || [];
  const topHypothesis = hypotheses[0] || null;
  const hasWarnings =
    (summary.unavailable_signals && summary.unavailable_signals.length > 0) ||
    !summary.topology_available ||
    (quality && (quality.parse_errors > 0 || quality.duplicate_count > 0));

  return (
    <div className="section-stack">
      <section className="card">
        <div className="section-header">
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              Run Overview · <code>{runDetail.id}</code>
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Case: <strong>{runDetail.case_id || runDetail.dataset_id}</strong> · Detector:{" "}
              <code>{runDetail.detector_name}</code> · Started:{" "}
              {formatTimestamp(runDetail.started_at)}
            </p>
          </div>
          <span className={statusBadgeClass(runDetail.status)}>
            {runDetail.status}
          </span>
        </div>

        {runDetail.status === "failed" ? (
          <div className="error-box" style={{ marginTop: "14px", marginBottom: 0 }}>
            <strong>Run Failed:</strong>{" "}
            {runDetail.error_message || "Unknown pipeline error."}
          </div>
        ) : (
          <div className="kpi-grid">
            <div className="kpi-box">
              <span className="kpi-label">Records Processed</span>
              <strong className="kpi-value">
                {(summary.records_processed ?? 0).toLocaleString()}
              </strong>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Windows Analyzed</span>
              <strong className="kpi-value">{summary.total_windows ?? 0}</strong>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Anomalies Detected</span>
              <strong className="kpi-value">{summary.anomaly_count ?? 0}</strong>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Affected Services</span>
              <strong className="kpi-value">
                {(summary.services_affected || []).length}
              </strong>
              <span className="kpi-sub">
                {(summary.services_affected || []).slice(0, 4).join(", ") || "None"}
                {(summary.services_affected || []).length > 4 ? " ..." : ""}
              </span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Dependency Graph</span>
              <strong className="kpi-value">
                {summary.topology_available
                  ? `${summary.topology_edge_count} edges`
                  : "Unavailable"}
              </strong>
              <span className="kpi-sub">
                {summary.topology_available ? "Derived from traces" : "Omitted in RCA"}
              </span>
            </div>
          </div>
        )}
      </section>

      {runDetail.status === "completed" ? (
        <div className="grid-2">
          <section className="card">
            <div className="section-header" style={{ marginBottom: "12px" }}>
              <h3 className="card-title" style={{ marginBottom: 0 }}>
                Telemetry Coverage &amp; Quality
              </h3>
              <button
                type="button"
                className="secondary"
                onClick={() => onNavigate("quality")}
              >
                Data Quality Details
              </button>
            </div>

            <div className="signal-row" style={{ marginTop: 0 }}>
              <span className="muted">Signals:</span>
              {(summary.available_signals || []).map((sig) => (
                <span key={sig} className="badge badge-ok">
                  {sig}
                </span>
              ))}
              {(summary.unavailable_signals || []).map((sig) => (
                <span key={sig} className="badge badge-warn">
                  missing: {sig}
                </span>
              ))}
              {summary.fault_type ? (
                <span className="badge badge-neutral">
                  Reference fault: {summary.fault_type}
                </span>
              ) : null}
            </div>

            {hasWarnings ? (
              <div className="warn-box">
                <strong>Coverage Notes:</strong>{" "}
                {!summary.topology_available
                  ? "Dependency topology unavailable; RCA excludes graph evidence. "
                  : ""}
                {quality?.duplicate_count > 0
                  ? `${quality.duplicate_count.toLocaleString()} duplicate rows observed. `
                  : ""}
                {quality?.parse_errors > 0
                  ? `${quality.parse_errors} parse error(s) recorded. `
                  : ""}
                {(summary.unavailable_signals || []).length > 0
                  ? `Unavailable signals: ${summary.unavailable_signals.join(", ")}.`
                  : ""}
              </div>
            ) : (
              <p className="muted" style={{ marginTop: "12px", marginBottom: 0 }}>
                All core telemetry modalities loaded cleanly.
              </p>
            )}

            <div className="quick-actions">
              <button
                type="button"
                className="secondary"
                onClick={() => onNavigate("timeline")}
              >
                Open Timeline &amp; Anomalies
              </button>
            </div>
          </section>

          <section className="card">
            <div className="section-header" style={{ marginBottom: "12px" }}>
              <h3 className="card-title" style={{ marginBottom: 0 }}>
                Top RCA Hypothesis Preview
              </h3>
              <button
                type="button"
                className="btn-primary"
                onClick={() => onNavigate("rca")}
              >
                Inspect Full RCA
              </button>
            </div>

            {!topHypothesis ? (
              <p className="muted" style={{ marginBottom: 0 }}>
                No anomalies were flagged in this run, so no root-cause hypotheses were generated.
              </p>
            ) : (
              <>
                <p className="muted" style={{ marginTop: 0 }}>
                  First anomaly <code>{topHypothesis.anomaly_id}</code> (symptom on{" "}
                  <strong>{topHypothesis.anomaly_service_id}</strong>):
                </p>
                <div className="preview-list">
                  {topHypothesis.ranked_candidates.slice(0, 3).map((cand) => (
                    <div key={cand.service_id} className="preview-row">
                      <div className="preview-label">
                        <span className="rank-pill">#{cand.rank}</span>
                        <strong>{cand.service_id}</strong>
                      </div>
                      <div className="preview-score">
                        <div className="score-bar-track">
                          <div
                            className="score-bar-fill"
                            style={{ width: `${Math.min(100, cand.score * 100)}%` }}
                          />
                        </div>
                        <span>{formatNumber(cand.score)}</span>
                      </div>
                    </div>
                  ))}
                </div>
                <p className="muted" style={{ marginTop: "12px", marginBottom: 0 }}>
                  {topHypothesis.diagnosis_note}
                </p>
              </>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
