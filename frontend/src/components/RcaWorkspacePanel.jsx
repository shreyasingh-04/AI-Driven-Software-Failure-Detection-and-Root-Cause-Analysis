import { AnomalyDetailPanel } from "./AnomalyDetailPanel";
import { RcaRankingPanel } from "./RcaRankingPanel";
import { formatNumber, formatShortTime } from "../utils/formatters";

export function RcaWorkspacePanel({
  anomalies,
  rca,
  selectedAnomalyId,
  onSelectAnomaly,
  groundTruthService,
}) {
  if (!anomalies || anomalies.length === 0) {
    return (
      <section className="card empty-state-card">
        <h2 className="card-title">Root Cause Analysis</h2>
        <p className="muted" style={{ margin: 0 }}>
          No anomalies were detected in the selected run, so no root-cause hypotheses were generated.
        </p>
      </section>
    );
  }

  const selectedAnomaly =
    anomalies.find((a) => a.anomaly_id === selectedAnomalyId) || anomalies[0];

  return (
    <div className="section-stack">
      <section className="card">
        <div className="section-header">
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              Incident &amp; Hypothesis Inspector
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Choose a detected anomaly interval to review its telemetry shift and ranked candidate causes.
            </p>
          </div>
          <label className="inline-label">
            <span>Selected Anomaly</span>
            <select
              value={selectedAnomaly?.anomaly_id || ""}
              onChange={(e) => onSelectAnomaly(e.target.value)}
            >
              {anomalies.map((anom) => (
                <option key={anom.anomaly_id} value={anom.anomaly_id}>
                  {anom.anomaly_id} · {anom.service_id} @ {formatShortTime(anom.start_time)} (score{" "}
                  {formatNumber(anom.anomaly_score, 2)})
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      <div className="rca-workspace-grid">
        <AnomalyDetailPanel anomaly={selectedAnomaly} />
        <RcaRankingPanel
          rca={rca}
          selectedAnomalyId={selectedAnomaly?.anomaly_id || ""}
          groundTruthService={groundTruthService}
        />
      </div>
    </div>
  );
}
