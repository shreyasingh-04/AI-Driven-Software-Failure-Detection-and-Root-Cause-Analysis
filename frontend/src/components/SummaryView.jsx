import {
  formatCaseName,
  formatDetectorName,
  formatPercent,
  formatServiceName,
  formatStatusLabel,
  formatTimestamp,
  statusBadgeClass,
} from "../utils/formatters";

export function SummaryView({ runDetail, quality, rca, onOpenTab }) {
  if (!runDetail) {
    return null;
  }

  const summary = runDetail.summary || {};
  const hypotheses = rca?.hypotheses || [];
  const firstHypothesis = hypotheses[0] || null;
  const topCause = firstHypothesis?.ranked_candidates?.[0] || null;
  const affected = summary.services_affected || [];
  const missingSignals = summary.unavailable_signals || [];

  return (
    <div className="stack">
      <section className="card">
        <div className="row-between">
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              {formatCaseName(runDetail.case_id || runDetail.dataset_id)}
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Detector: <strong>{formatDetectorName(runDetail.detector_name)}</strong> · Checked:{" "}
              {formatTimestamp(runDetail.started_at)}
            </p>
          </div>
          <span className={statusBadgeClass(runDetail.status)}>
            {formatStatusLabel(runDetail.status)}
          </span>
        </div>

        {runDetail.status === "failed" ? (
          <div className="error-box" style={{ marginTop: "14px", marginBottom: 0 }}>
            <strong>Run Failed:</strong>{" "}
            {runDetail.error_message || "Could not complete this analysis."}
          </div>
        ) : (
          <>
            <div className="info-box" style={{ marginTop: "14px", marginBottom: 0 }}>
              <strong>Plain Summary:</strong>{" "}
              {summary.anomaly_count > 0
                ? `Found ${summary.anomaly_count} unusual time window(s) across ${affected.length} service(s). Most likely root cause: ${
                    topCause ? `${formatServiceName(topCause.service_id)} (${formatPercent(topCause.score)} match)` : "Unknown"
                  }.`
                : "No unusual behavior or alerts were detected in this run."}
            </div>

            <div className="stat-grid">
              <div className="stat-box stat-highlight">
                <span className="stat-label">Most Likely Root Cause</span>
                <strong className="stat-value">
                  {topCause ? formatServiceName(topCause.service_id) : "None"}
                </strong>
                <span className="stat-sub">
                  {topCause
                    ? `Match score: ${formatPercent(topCause.score)}`
                    : "No failure detected"}
                </span>
              </div>

              <div className="stat-box">
                <span className="stat-label">Alerts Found</span>
                <strong className="stat-value">{summary.anomaly_count ?? 0}</strong>
                <span className="stat-sub">
                  out of {summary.total_windows ?? 0} time windows
                </span>
              </div>

              <div className="stat-box">
                <span className="stat-label">Services With Alerts</span>
                <strong className="stat-value">{affected.length}</strong>
                <span className="stat-sub">
                  {affected.slice(0, 3).map(formatServiceName).join(", ") || "None"}
                  {affected.length > 3 ? ` +${affected.length - 3} more` : ""}
                </span>
              </div>

              <div className="stat-box">
                <span className="stat-label">Telemetry Scanned</span>
                <strong className="stat-value">
                  {(summary.records_processed ?? 0).toLocaleString()}
                </strong>
                <span className="stat-sub">
                  Signals: {(summary.available_signals || []).join(", ") || "—"}
                </span>
              </div>
            </div>
          </>
        )}
      </section>

      {runDetail.status === "completed" ? (
        <div className="two-col">
          <section className="card">
            <div className="row-between" style={{ marginBottom: "12px" }}>
              <h3 className="card-title" style={{ marginBottom: 0 }}>
                Top Root-Cause Candidates
              </h3>
              <button
                type="button"
                className="btn-primary"
                onClick={() => onOpenTab("root-cause")}
              >
                See Why
              </button>
            </div>

            {!firstHypothesis ? (
              <p className="muted" style={{ margin: 0 }}>
                No alerts were detected, so no root-cause ranking was generated.
              </p>
            ) : (
              <>
                <p className="muted" style={{ marginTop: 0 }}>
                  First alert appeared on{" "}
                  <strong>{formatServiceName(firstHypothesis.anomaly_service_id)}</strong>.
                  Ranked probable causes:
                </p>
                <div className="list-stack">
                  {firstHypothesis.ranked_candidates.slice(0, 3).map((cand) => (
                    <div key={cand.service_id} className="list-row">
                      <div className="row-inline">
                        <span className="rank-pill">#{cand.rank}</span>
                        <strong>{formatServiceName(cand.service_id)}</strong>
                      </div>
                      <div className="score-group">
                        <div className="bar-track">
                          <div
                            className="bar-fill"
                            style={{ width: `${Math.min(100, cand.score * 100)}%` }}
                          />
                        </div>
                        <span>{formatPercent(cand.score)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </section>

          <section className="card">
            <div className="row-between" style={{ marginBottom: "12px" }}>
              <h3 className="card-title" style={{ marginBottom: 0 }}>
                Next Step: Inspect Charts &amp; Alerts
              </h3>
              <button
                type="button"
                className="btn-outline"
                onClick={() => onOpenTab("charts")}
              >
                Open Charts &amp; Alerts
              </button>
            </div>

            <div className="chip-row">
              {(summary.available_signals || []).map((sig) => (
                <span key={sig} className="badge badge-ok">
                  {sig} ready
                </span>
              ))}
              {missingSignals.map((sig) => (
                <span key={sig} className="badge badge-warn">
                  no {sig}
                </span>
              ))}
              <span className="badge badge-neutral">
                {summary.topology_available
                  ? `${summary.topology_edge_count} service links mapped`
                  : "service map unavailable"}
              </span>
            </div>

            <p className="muted" style={{ marginTop: "12px", marginBottom: "12px" }}>
              {quality?.parse_errors > 0
                ? `${quality.parse_errors} unreadable records were skipped safely. `
                : "All telemetry files loaded cleanly without format errors. "}
              Open <strong>Charts &amp; Alerts</strong> to see exactly when scores spiked and which service spiked first.
            </p>

            <button
              type="button"
              className="btn-outline"
              onClick={() => onOpenTab("history")}
            >
              View History &amp; Data Health
            </button>
          </section>
        </div>
      ) : null}
    </div>
  );
}
