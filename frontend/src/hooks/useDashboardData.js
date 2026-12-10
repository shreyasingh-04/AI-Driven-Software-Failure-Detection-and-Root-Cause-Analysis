import { useCallback, useEffect, useState } from "react";
import {
  createAnalysisRun,
  createDataset,
  fetchAnalysisRuns,
  fetchDatasets,
  fetchHealth,
  fetchRunAnomalies,
  fetchRunDetail,
  fetchRunQuality,
  fetchRunRca,
  fetchRunTimeline,
} from "../api/client";

export function useDashboardData() {
  const [health, setHealth] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [runs, setRuns] = useState([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [runDetail, setRunDetail] = useState(null);
  const [anomalies, setAnomalies] = useState([]);
  const [rca, setRca] = useState(null);
  const [quality, setQuality] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [selectedAnomalyId, setSelectedAnomalyId] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingRunDetails, setLoadingRunDetails] = useState(false);
  const [runningAnalysis, setRunningAnalysis] = useState(false);
  const [submittingDataset, setSubmittingDataset] = useState(false);
  const [error, setError] = useState("");

  const loadRunResults = useCallback(async (runId) => {
    if (!runId) {
      setRunDetail(null);
      setAnomalies([]);
      setRca(null);
      setQuality(null);
      setTimeline(null);
      setSelectedAnomalyId("");
      return;
    }

    setLoadingRunDetails(true);
    try {
      const [detailRes, anomRes, rcaRes, qualRes, timeRes] = await Promise.all([
        fetchRunDetail(runId),
        fetchRunAnomalies(runId),
        fetchRunRca(runId),
        fetchRunQuality(runId),
        fetchRunTimeline(runId),
      ]);
      setRunDetail(detailRes);
      const anomList = anomRes?.anomalies || [];
      setAnomalies(anomList);
      setRca(rcaRes);
      setQuality(qualRes);
      setTimeline(timeRes);
      setSelectedAnomalyId(anomList[0]?.anomaly_id || "");
    } catch (err) {
      setError(err.message || "Failed to load run details.");
    } finally {
      setLoadingRunDetails(false);
    }
  }, []);

  const refresh = useCallback(
    async (preferredRunId = null) => {
      setLoading(true);
      setError("");
      try {
        const [healthRes, datasetsRes, runsRes] = await Promise.all([
          fetchHealth(),
          fetchDatasets(),
          fetchAnalysisRuns(),
        ]);
        setHealth(healthRes);
        setDatasets(datasetsRes?.datasets || []);
        const runList = runsRes?.runs || [];
        setRuns(runList);

        const targetRunId =
          preferredRunId ||
          (selectedRunId && runList.some((r) => r.id === selectedRunId)
            ? selectedRunId
            : runList[0]?.id || "");

        setSelectedRunId(targetRunId);
        await loadRunResults(targetRunId);
      } catch (err) {
        setError(err.message || "Unable to reach backend API.");
      } finally {
        setLoading(false);
      }
    },
    [loadRunResults, selectedRunId]
  );

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectRun = useCallback(
    async (runId) => {
      setSelectedRunId(runId);
      setError("");
      await loadRunResults(runId);
    },
    [loadRunResults]
  );

  const registerDataset = useCallback(
    async (payload) => {
      setSubmittingDataset(true);
      setError("");
      try {
        await createDataset(payload);
        await refresh();
        return true;
      } catch (err) {
        setError(err.message || "Failed to register dataset.");
        return false;
      } finally {
        setSubmittingDataset(false);
      }
    },
    [refresh]
  );

  const startAnalysisRun = useCallback(
    async (payload) => {
      setRunningAnalysis(true);
      setError("");
      try {
        const created = await createAnalysisRun(payload);
        await refresh(created.id);
        return true;
      } catch (err) {
        setError(err.message || "Analysis run failed.");
        await refresh();
        return false;
      } finally {
        setRunningAnalysis(false);
      }
    },
    [refresh]
  );

  return {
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
  };
}
