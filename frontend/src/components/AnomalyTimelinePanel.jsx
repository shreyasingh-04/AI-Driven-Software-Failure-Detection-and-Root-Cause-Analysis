import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatNumber, formatShortTime } from "../utils/formatters";

export function AnomalyTimelinePanel({
  timeline,
  anomalies,
  selectedAnomalyId,
  onInspectAnomaly,
}) {
  const [selectedService, setSelectedService] = useState("all");
  const [selectedMetric, setSelectedMetric] = useState("");

  const services = timeline?.services || [];
  const points = timeline?.points || [];

  useEffect(() => {
    setSelectedService("all");
    setSelectedMetric("");
  }, [timeline?.run_id]);

  const availableMetrics = useMemo(() => {
    const keys = new Set();
    for (const pt of points) {
      if (selectedService === "all" || pt.service_id === selectedService) {
        Object.keys(pt.feature_context || {}).forEach((k) => keys.add(k));
      }
    }
    return Array.from(keys).sort();
  }, [points, selectedService]);

  useEffect(() => {
    if (availableMetrics.length > 0 && !availableMetrics.includes(selectedMetric)) {
      const preferred =
        availableMetrics.find((m) => m.includes("cpu")) ||
        availableMetrics.find((m) => m.includes("latency")) ||
        availableMetrics[0];
      setSelectedMetric(preferred);
    }
  }, [availableMetrics, selectedMetric]);

  const chartData = useMemo(() => {
    if (points.length === 0) {
      return [];
    }

    if (selectedService !== "all") {
      return points
        .filter((p) => p.service_id === selectedService)
        .map((p) => ({
          startTime: p.start_time,
          label: formatShortTime(p.start_time),
          score: p.anomaly_score,
          isAnomaly: p.is_anomaly,
          metricValue:
            selectedMetric && p.feature_context
              ? p.feature_context[selectedMetric] ?? null
              : null,
        }));
    }

    const byWindow = new Map();
    for (const pt of points) {
      const existing = byWindow.get(pt.start_time);
      const val =
        selectedMetric && pt.feature_context
          ? pt.feature_context[selectedMetric] ?? null
          : null;
      if (!existing) {
        byWindow.set(pt.start_time, {
          startTime: pt.start_time,
          label: formatShortTime(pt.start_time),
          score: pt.anomaly_score,
          isAnomaly: pt.is_anomaly,
          metricValue: val,
        });
      } else {
        if (pt.anomaly_score > existing.score) {
          existing.score = pt.anomaly_score;
        }
        if (pt.is_anomaly) {
          existing.isAnomaly = true;
        }
        if (val !== null && (existing.metricValue === null || val > existing.metricValue)) {
          existing.metricValue = val;
        }
      }
    }
    return Array.from(byWindow.values());
  }, [points, selectedService, selectedMetric]);

  const injectLabel = useMemo(() => {
    if (!timeline?.inject_time || chartData.length === 0) {
      return null;
    }
    const injectMs = timeline.inject_time * 1000;
    let closest = null;
    let minDiff = Infinity;
    for (const row of chartData) {
      const ts = new Date(row.startTime).getTime();
      const diff = Math.abs(ts - injectMs);
      if (diff < minDiff) {
        minDiff = diff;
        closest = row.label;
      }
    }
    return closest;
  }, [timeline?.inject_time, chartData]);

  const filteredAnomalies = useMemo(() => {
    if (selectedService === "all") {
      return anomalies;
    }
    return anomalies.filter((a) => a.service_id === selectedService);
  }, [anomalies, selectedService]);

  const renderDot = (props) => {
    const { cx, cy, payload } = props;
    if (cx === undefined || cy === undefined || !payload.isAnomaly) {
      return null;
    }
    return (
      <circle
        key={`dot-${payload.startTime}`}
        cx={cx}
        cy={cy}
        r={5}
        fill="#dc2626"
        stroke="#ffffff"
        strokeWidth={1.5}
      />
    );
  };

  return (
    <div className="section-stack">
      <section className="card">
        <div className="section-header">
          <h2 className="card-title" style={{ marginBottom: 0 }}>
            Anomaly Score &amp; Metric Timeline
          </h2>
          <div className="inline-filters">
            <label className="inline-label">
              <span>Service</span>
              <select
                value={selectedService}
                onChange={(e) => setSelectedService(e.target.value)}
              >
                <option value="all">All Services (max score)</option>
                {services.map((svc) => (
                  <option key={svc} value={svc}>
                    {svc}
                  </option>
                ))}
              </select>
            </label>
            <label className="inline-label">
              <span>Telemetry Metric</span>
              <select
                value={selectedMetric}
                onChange={(e) => setSelectedMetric(e.target.value)}
                disabled={availableMetrics.length === 0}
              >
                {availableMetrics.length === 0 ? (
                  <option value="">No metrics</option>
                ) : (
                  availableMetrics.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))
                )}
              </select>
            </label>
          </div>
        </div>

        {chartData.length === 0 ? (
          <p className="muted" style={{ marginTop: "12px" }}>
            No timeline window scores available for this run.
          </p>
        ) : (
          <div className="charts-grid">
            <div className="chart-box">
              <h3 className="chart-subtitle">
                Anomaly Score Over Time{" "}
                <span className="muted">(red dots = anomalous windows)</span>
              </h3>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={24} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  {injectLabel ? (
                    <ReferenceLine
                      x={injectLabel}
                      stroke="#d97706"
                      strokeDasharray="4 4"
                      label={{ value: "Fault Onset", position: "top", fill: "#b45309", fontSize: 11 }}
                    />
                  ) : null}
                  <Line
                    type="monotone"
                    dataKey="score"
                    name="Anomaly Score"
                    stroke="#2563eb"
                    strokeWidth={2}
                    dot={renderDot}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="chart-box">
              <h3 className="chart-subtitle">
                Observed Feature: <code>{selectedMetric || "—"}</code>
              </h3>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={24} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  {injectLabel ? (
                    <ReferenceLine x={injectLabel} stroke="#d97706" strokeDasharray="4 4" />
                  ) : null}
                  <Line
                    type="monotone"
                    dataKey="metricValue"
                    name={selectedMetric || "Metric"}
                    stroke="#0f766e"
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </section>

      <section className="card">
        <h3 className="card-title">
          Detected Anomaly Windows ({filteredAnomalies.length})
        </h3>
        {filteredAnomalies.length === 0 ? (
          <p className="muted" style={{ marginBottom: 0 }}>
            No anomalies detected for the current service filter.
          </p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Service</th>
                  <th>Window Start</th>
                  <th>Window End</th>
                  <th>Score</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredAnomalies.map((anom) => {
                  const isSelected = anom.anomaly_id === selectedAnomalyId;
                  return (
                    <tr
                      key={anom.anomaly_id}
                      className={isSelected ? "selected-row" : ""}
                    >
                      <td>
                        <code>{anom.anomaly_id}</code>
                      </td>
                      <td>
                        <strong>{anom.service_id}</strong>
                      </td>
                      <td>{formatShortTime(anom.start_time)}</td>
                      <td>{formatShortTime(anom.end_time)}</td>
                      <td>{formatNumber(anom.anomaly_score)}</td>
                      <td>
                        <button
                          type="button"
                          className={isSelected ? "btn-primary" : "secondary"}
                          onClick={() => onInspectAnomaly(anom.anomaly_id)}
                        >
                          Inspect in RCA
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
