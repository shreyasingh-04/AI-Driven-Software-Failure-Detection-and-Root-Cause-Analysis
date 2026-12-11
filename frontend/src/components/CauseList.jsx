import { formatPercent, formatServiceName } from "../utils/formatters";

export function CauseList({ rca, selectedAnomalyId, groundTruthService }) {
  if (!rca) {
    return (
      <section className="card">
        <h2 className="card-title">Likely Root Causes</h2>
        <p className="muted" style={{ margin: 0 }}>
          Run a system check to see ranked root causes and reasons.
        </p>
      </section>
    );
  }

  const hypotheses = rca.hypotheses || [];
  const active =
    hypotheses.find((h) => h.anomaly_id === selectedAnomalyId) || hypotheses[0];

  return (
    <section className="card">
      <div className="row-between">
        <h2 className="card-title" style={{ marginBottom: 0 }}>
          Likely Root Causes
        </h2>
        {groundTruthService ? (
          <span className="badge badge-neutral">
            Actual Fault Label: {formatServiceName(groundTruthService)}
          </span>
        ) : null}
      </div>

      <div className="info-box" style={{ marginTop: "12px" }}>
        {active?.diagnosis_note || rca.diagnosis_disclaimer}
      </div>

      {!active ? (
        <p className="muted" style={{ margin: 0 }}>
          No alerts were flagged, so no root-cause ranking was generated.
        </p>
      ) : (
        <>
          <p className="muted" style={{ marginTop: 0 }}>
            Alert appeared on <strong>{formatServiceName(active.anomaly_service_id)}</strong> ·{" "}
            {active.topology_available
              ? "Used service call map from traces"
              : "Service call map unavailable"}
          </p>

          <div className="list-stack">
            {active.ranked_candidates.map((cand) => {
              const breakdown = Object.entries(cand.score_breakdown || {});
              return (
                <div key={cand.service_id} className="cause-card">
                  <div className="row-between">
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
                      <span className="badge badge-ok">
                        {formatPercent(cand.score)} match
                      </span>
                    </div>
                  </div>

                  {breakdown.length > 0 ? (
                    <div className="chip-row" style={{ marginTop: "8px" }}>
                      {breakdown.map(([dim, val]) => (
                        <span key={dim} className="chip">
                          {dim.replace(/_/g, " ")}: {formatPercent(val)}
                        </span>
                      ))}
                    </div>
                  ) : null}

                  <div className="two-col" style={{ marginTop: "10px" }}>
                    <div>
                      <strong className="mini-heading">Why it was flagged</strong>
                      <ul className="compact-list">
                        {(cand.evidence || []).map((ev, idx) => (
                          <li key={idx}>{ev}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <strong className="mini-heading">Data Gaps / Notes</strong>
                      {(cand.uncertainty || []).length === 0 ? (
                        <p className="muted" style={{ margin: "4px 0 0" }}>
                          No missing-data gaps for this service.
                        </p>
                      ) : (
                        <ul className="compact-list warn-list">
                          {cand.uncertainty.map((unc, idx) => (
                            <li key={idx}>{unc}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
