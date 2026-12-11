import { AlertDetails } from "./AlertDetails";
import { CauseList } from "./CauseList";
import { formatNumber, formatServiceName, formatShortTime } from "../utils/formatters";

export function RootCauseView({
  anomalies,
  rca,
  selectedAnomalyId,
  onSelectAnomaly,
  groundTruthService,
}) {
  if (!anomalies || anomalies.length === 0) {
    return (
      <section className="card empty-card">
        <h2 className="card-title">Root Cause Finder</h2>
        <p className="muted" style={{ margin: 0 }}>
          No alerts were detected in this check, so there are no root causes to explain.
        </p>
      </section>
    );
  }

  const selected =
    anomalies.find((a) => a.anomaly_id === selectedAnomalyId) || anomalies[0];

  return (
    <div className="stack">
      <section className="card">
        <div className="row-between">
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              Root Cause Finder
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Choose an alert below to see which service likely started the problem and why.
            </p>
          </div>
          <label className="inline-field">
            <span>Alert</span>
            <select
              value={selected?.anomaly_id || ""}
              onChange={(e) => onSelectAnomaly(e.target.value)}
            >
              {anomalies.map((anom) => (
                <option key={anom.anomaly_id} value={anom.anomaly_id}>
                  {formatServiceName(anom.service_id)} @ {formatShortTime(anom.start_time)} (score{" "}
                  {formatNumber(anom.anomaly_score)})
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      <div className="split-layout">
        <AlertDetails alert={selected} />
        <CauseList
          rca={rca}
          selectedAnomalyId={selected?.anomaly_id || ""}
          groundTruthService={groundTruthService}
        />
      </div>
    </div>
  );
}
