import { useCallback, useEffect, useState } from "react";
import {
  createAnalysisRun,
  createDataset,
  fetchAnalysisRuns,
  fetchDatasets,
  fetchHealth,
} from "../api/client";

export function useDashboardData() {
  const [health, setHealth] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const refresh = useCallback(async () => {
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
      setRuns(runsRes?.runs || []);
    } catch (err) {
      setError(err.message || "Unable to reach backend API.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const registerDataset = useCallback(
    async (payload) => {
      setSubmitting(true);
      setError("");
      try {
        await createDataset(payload);
        await refresh();
        return true;
      } catch (err) {
        setError(err.message || "Failed to register dataset.");
        return false;
      } finally {
        setSubmitting(false);
      }
    },
    [refresh]
  );

  const startAnalysisRun = useCallback(
    async (payload) => {
      setSubmitting(true);
      setError("");
      try {
        await createAnalysisRun(payload);
        await refresh();
        return true;
      } catch (err) {
        setError(err.message || "Failed to create analysis run.");
        return false;
      } finally {
        setSubmitting(false);
      }
    },
    [refresh]
  );

  return {
    health,
    datasets,
    runs,
    loading,
    error,
    submitting,
    refresh,
    registerDataset,
    startAnalysisRun,
  };
}
