import { formatNumber } from "../utils/formatters";

export function RcaRankingPanel({ rca, selectedAnomalyId, groundTruthService }) {
  if (!rca) {
    return (
      <section className="card">
        <h2 className="card-title">Ranked Root-Cause Candidates</h2>
        <p className="muted" style={{ margin: 0 }}>
          Run an analysis to view ranked root-cause hypotheses and supporting evidence.
        </p>
      </section>
    );
  }

  const hypotheses = rca.hypotheses || [];
  const activeHypothesis =
    hypotheses.find((h) => h.anomaly_id === selectedAnomalyId) || hypotheses[0];

  return (
    <section className="card">
      <div className="section-header">
        <h2 className="card-title" style={{ marginBottom: 0 }}>
          Ranked Root-Cause Candidates
        </h2>
        {groundTruthService ? (
          <span className="badge badge-neutral">
            Benchmark Label: {groundTruthService}
          </span>
        ) : null}
      </div>

      <div className="info-box" style={{ marginTop: "12px" }}>
        <strong>Diagnostic Note:</strong>{" "}
        {activeHypothesis?.diagnosis_note || rca.diagnosis_disclaimer}
      </div>

      {!activeHypothesis ? (
        <p className="muted" style={{ marginBottom: 0 }}>
          No anomalies were detected in this run, so no root-cause hypotheses were generated.
        </p>
      ) : (
        <>
          <p className="muted" style={{ marginTop: 0 }}>
            Candidates for <code>{activeHypothesis.anomaly_id}</code> (symptom observed on{" "}
            <strong>{activeHypothesis.anomaly_service_id}</strong>) · Topology{" "}
            {activeHypothesis.topology_available ? "included from traces" : "unavailable (omitted)"}
          </p>

          <div className="rca-list">
            {activeHypothesis.ranked_candidates.map((cand) => {
              const breakdownEntries = Object.entries(cand.score_breakdown || {});
              return (
                <div key={cand.service_id} className="rca-card">
                  <div className="rca-header">
                    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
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
                      <span className="badge badge-ok">
                        {formatNumber(cand.score)}
                      </span>
                    </div>
                  </div>

                  {breakdownEntries.length > 0 ? (
                    <div className="breakdown-row">
                      {breakdownEntries.map(([dim, val]) => (
                        <span key={dim} className="breakdown-chip">
                          {dim.replace(/_/g, " ")}: {formatNumber(val, 2)}
                        </span>
                      ))}
                    </div>
                  ) : null}

                  <div className="rca-columns">
                    <div>
                      <strong className="mini-heading">Supporting Evidence</strong>
                      <ul className="compact-list">
                        {(cand.evidence || []).map((ev, idx) => (
                          <li key={idx}>{ev}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <strong className="mini-heading">Uncertainty &amp; Gaps</strong>
                      {(cand.uncertainty || []).length === 0 ? (
                        <p className="muted" style={{ margin: "4px 0 0" }}>
                          No missing-signal gaps flagged for this candidate.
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
