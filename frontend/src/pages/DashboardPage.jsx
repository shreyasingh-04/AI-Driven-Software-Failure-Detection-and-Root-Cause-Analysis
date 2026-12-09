import { DatasetPanel } from "../components/DatasetPanel";
import { RunHistoryPanel } from "../components/RunHistoryPanel";
import { StatusBanner } from "../components/StatusBanner";
import { useDashboardData } from "../hooks/useDashboardData";

export function DashboardPage() {
  const {
    health,
    datasets,
    runs,
    loading,
    error,
    submitting,
    refresh,
    registerDataset,
    startAnalysisRun,
  } = useDashboardData();

  return (
    <main className="app-shell">
      <header className="app-header">
        <div>
          <h1 className="app-title">
            Software Failure Detection &amp; Root Cause Analysis
          </h1>
          <p className="app-subtitle">
            Frontend application shell connected to FastAPI and SQLite. Anomaly charts and ranked RCA panels will connect once the telemetry pipeline is implemented.
          </p>
        </div>
      </header>

      {error ? (
        <div className="error-box" role="alert">
          {error}
        </div>
      ) : null}

      <StatusBanner health={health} loading={loading} onRefresh={refresh} />

      <div className="grid-2">
        <DatasetPanel
          datasets={datasets}
          submitting={submitting}
          onRegister={registerDataset}
        />
        <RunHistoryPanel
          datasets={datasets}
          runs={runs}
          submitting={submitting}
          onCreateRun={startAnalysisRun}
        />
      </div>

      <section className="card">
        <h2 className="card-title">Pipeline Diagnostics (Pending Integration)</h2>
        <p className="muted" style={{ margin: 0 }}>
          Recharts anomaly timelines, anomaly details, ranked RCA hypotheses with evidence/uncertainty, and data-quality warnings will render here after Members 1–4 connect the real pipeline outputs.
        </p>
      </section>
    </main>
  );
}
