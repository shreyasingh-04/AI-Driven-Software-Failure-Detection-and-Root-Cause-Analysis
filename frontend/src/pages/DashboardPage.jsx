import { useState } from "react";
import { AnomalyTimelinePanel } from "../components/AnomalyTimelinePanel";
import { DataQualityPanel } from "../components/DataQualityPanel";
import { DatasetPanel } from "../components/DatasetPanel";
import { OverviewCards } from "../components/OverviewCards";
import { RcaWorkspacePanel } from "../components/RcaWorkspacePanel";
import { RunControlsPanel } from "../components/RunControlsPanel";
import { RunHistoryPanel } from "../components/RunHistoryPanel";
import { StatusBanner } from "../components/StatusBanner";
import { useDashboardData } from "../hooks/useDashboardData";
import { statusBadgeClass } from "../utils/formatters";

export function DashboardPage() {
  const [activeTab, setActiveTab] = useState("overview");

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

  const hasCompletedRun = Boolean(runDetail && runDetail.status === "completed");
  const qualityIssueCount =
    (quality?.unavailable_signals?.length || 0) + (quality?.parse_errors || 0);

  const navItems = [
    { id: "overview", label: "Overview", badge: null },
    {
      id: "timeline",
      label: "Timeline & Anomalies",
      badge: hasCompletedRun ? anomalies.length : null,
    },
    {
      id: "rca",
      label: "Root Cause Analysis",
      badge: hasCompletedRun ? rca?.hypotheses?.length ?? 0 : null,
    },
    {
      id: "quality",
      label: "Data Quality",
      badge: hasCompletedRun && qualityIssueCount > 0 ? qualityIssueCount : null,
    },
    { id: "history", label: "Analysis History", badge: runs.length || null },
    { id: "datasets", label: "Datasets", badge: datasets.length || null },
  ];

  async function handleRunAnalysis(payload) {
    const ok = await startAnalysisRun(payload);
    if (ok) {
      setActiveTab("overview");
    }
  }

  function handleInspectAnomaly(anomalyId) {
    setSelectedAnomalyId(anomalyId);
    setActiveTab("rca");
  }

  async function handleOpenRunFromHistory(runId) {
    await selectRun(runId);
    setActiveTab("overview");
  }

  function renderMainSection() {
    if (activeTab === "datasets") {
      return (
        <DatasetPanel
          datasets={datasets}
          submitting={submittingDataset}
          onRegister={registerDataset}
        />
      );
    }

    if (activeTab === "history") {
      return (
        <RunHistoryPanel
          runs={runs}
          selectedRunId={selectedRunId}
          onSelectRun={handleOpenRunFromHistory}
        />
      );
    }

    if (activeTab === "timeline") {
      if (!hasCompletedRun) {
        return (
          <OverviewCards
            runDetail={runDetail}
            quality={quality}
            rca={rca}
            onNavigate={setActiveTab}
          />
        );
      }
      return (
        <AnomalyTimelinePanel
          timeline={timeline}
          anomalies={anomalies}
          selectedAnomalyId={selectedAnomalyId}
          onInspectAnomaly={handleInspectAnomaly}
        />
      );
    }

    if (activeTab === "rca") {
      if (!hasCompletedRun) {
        return (
          <OverviewCards
            runDetail={runDetail}
            quality={quality}
            rca={rca}
            onNavigate={setActiveTab}
          />
        );
      }
      return (
        <RcaWorkspacePanel
          anomalies={anomalies}
          rca={rca}
          selectedAnomalyId={selectedAnomalyId}
          onSelectAnomaly={setSelectedAnomalyId}
          groundTruthService={runDetail?.summary?.ground_truth_service}
        />
      );
    }

    if (activeTab === "quality") {
      return <DataQualityPanel quality={quality} />;
    }

    return (
      <OverviewCards
        runDetail={runDetail}
        quality={quality}
        rca={rca}
        onNavigate={setActiveTab}
      />
    );
  }

  return (
    <div className="workspace-layout">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-title">Telemetry Diagnosis</div>
          <div className="brand-subtitle">Failure Detection &amp; RCA</div>
        </div>

        <nav className="sidebar-nav" aria-label="Dashboard sections">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${activeTab === item.id ? "nav-item-active" : ""}`}
              onClick={() => setActiveTab(item.id)}
            >
              <span>{item.label}</span>
              {item.badge !== null ? (
                <span className="nav-badge">{item.badge}</span>
              ) : null}
            </button>
          ))}
        </nav>

        <StatusBanner
          health={health}
          loading={loading}
          onRefresh={() => refresh()}
        />
      </aside>

      <div className="workspace-main">
        <header className="topbar">
          <div className="topbar-inner">
            <RunControlsPanel
              datasets={datasets}
              running={runningAnalysis}
              onRunAnalysis={handleRunAnalysis}
            />
            {runDetail ? (
              <div className="active-run-pill">
                <span className="muted">Viewing:</span>
                <code>{runDetail.id}</code>
                <span className={statusBadgeClass(runDetail.status)}>
                  {runDetail.status}
                </span>
              </div>
            ) : null}
          </div>
        </header>

        <main className="workspace-content">
          {error ? (
            <div className="error-box" role="alert">
              {error}
            </div>
          ) : null}

          {runningAnalysis ? (
            <div className="info-box">
              Running ingestion, preprocessing, anomaly detection, and RCA pipeline...
            </div>
          ) : null}

          {loadingRunDetails ? (
            <div className="info-box">Loading persisted run details from SQLite...</div>
          ) : null}

          {renderMainSection()}
        </main>
      </div>
    </div>
  );
}
