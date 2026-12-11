import { useState } from "react";
import { ChartsAndAlerts } from "../components/ChartsAndAlerts";
import { DataHealth } from "../components/DataHealth";
import { Datasets } from "../components/Datasets";
import { PastRuns } from "../components/PastRuns";
import { RootCauseView } from "../components/RootCauseView";
import { RunBar } from "../components/RunBar";
import { ServerStatus } from "../components/ServerStatus";
import { SummaryView } from "../components/SummaryView";
import { useDashboardData } from "../hooks/useDashboardData";

export function DashboardPage() {
  const [tab, setTab] = useState("home");

  const {
    health,
    datasets,
    runs,
    selectedRunId,
    runDetail,
    anomalies,
    rca,
    quality,
    timeline,
    selectedAnomalyId,
    setSelectedAnomalyId,
    loading,
    loadingRunDetails,
    runningAnalysis,
    submittingDataset,
    error,
    refresh,
    selectRun,
    registerDataset,
    startAnalysisRun,
  } = useDashboardData();

  const isCompleted = Boolean(runDetail && runDetail.status === "completed");

  const tabs = [
    { id: "home", label: "Home", count: null },
    { id: "charts", label: "Charts & Alerts", count: isCompleted ? anomalies.length : null },
    { id: "root-cause", label: "Root Cause", count: isCompleted ? rca?.hypotheses?.length ?? 0 : null },
    { id: "history", label: "History & Data", count: runs.length || null },
  ];

  async function handleRun(payload) {
    const ok = await startAnalysisRun(payload);
    if (ok) {
      setTab("home");
    }
  }

  function handleCheckCause(anomalyId) {
    setSelectedAnomalyId(anomalyId);
    setTab("root-cause");
  }

  async function handleOpenRun(runId) {
    await selectRun(runId);
    setTab("home");
  }

  function renderContent() {
    if (tab === "charts") {
      if (!isCompleted) {
        return (
          <p className="muted" style={{ margin: 0 }}>
            Click <strong>Run Analysis</strong> above to view charts and alerts.
          </p>
        );
      }
      return (
        <ChartsAndAlerts
          timeline={timeline}
          anomalies={anomalies}
          selectedAnomalyId={selectedAnomalyId}
          onCheckCause={handleCheckCause}
        />
      );
    }

    if (tab === "root-cause") {
      if (!isCompleted) {
        return (
          <p className="muted" style={{ margin: 0 }}>
            Click <strong>Run Analysis</strong> above to view root-cause candidates.
          </p>
        );
      }
      return (
        <RootCauseView
          anomalies={anomalies}
          rca={rca}
          selectedAnomalyId={selectedAnomalyId}
          onSelectAnomaly={setSelectedAnomalyId}
          groundTruthService={runDetail?.summary?.ground_truth_service}
        />
      );
    }

    if (tab === "history") {
      return (
        <div className="stack">
          <PastRuns
            runs={runs}
            selectedRunId={selectedRunId}
            onSelectRun={handleOpenRun}
          />
          <DataHealth quality={quality} />
          <Datasets
            datasets={datasets}
            submitting={submittingDataset}
            onAdd={registerDataset}
          />
        </div>
      );
    }

    return (
      <SummaryView
        runDetail={runDetail}
        quality={quality}
        rca={rca}
        onOpenTab={setTab}
      />
    );
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="container header-row">
          <div>
            <h1 className="app-title">Software Failure Detection &amp; Root Cause Analysis</h1>
            <p className="app-subtitle">
              1. Pick a scenario &amp; detection mode · 2. Inspect Charts &amp; Alerts · 3. Review the ranked Root Cause.
            </p>
          </div>
          <ServerStatus health={health} loading={loading} onRefresh={() => refresh()} />
        </div>

        <div className="container nav-row" role="tablist" aria-label="Main sections">
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              className={`tab-btn ${tab === item.id ? "tab-btn-active" : ""}`}
              onClick={() => setTab(item.id)}
            >
              <span>{item.label}</span>
              {item.count !== null ? <span className="tab-count">{item.count}</span> : null}
            </button>
          ))}
        </div>
      </header>

      <section className="run-section">
        <div className="container">
          <RunBar
            datasets={datasets}
            running={runningAnalysis}
            onRun={handleRun}
          />
        </div>
      </section>

      <main className="container main-content">
        {error ? (
          <div className="error-box" role="alert">
            {error}
          </div>
        ) : null}

        {runningAnalysis ? (
          <div className="info-box">
            Scanning system data, detecting alerts, and ranking root causes...
          </div>
        ) : null}

        {loadingRunDetails ? (
          <div className="info-box">Loading saved results...</div>
        ) : null}

        {renderContent()}
      </main>
    </div>
  );
}
