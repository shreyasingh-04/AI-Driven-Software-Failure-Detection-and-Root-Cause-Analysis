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
import {
  formatCompactNumber,
  formatMetricName,
  formatNumber,
  formatServiceName,
  formatShortTime,
} from "../utils/formatters";

function ScoreTooltip({ active, payload }) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const row = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <div className="tooltip-time">{row.label}</div>
      <div>
        Service: <strong>{formatServiceName(row.serviceId)}</strong>
      </div>
      <div>
        Anomaly Score: <strong>{formatNumber(row.score, 3)}</strong>
      </div>
      <div>
        Status:{" "}
        <strong className={row.isAnomaly ? "text-err" : "text-ok"}>
          {row.isAnomaly ? "ALERT (Unusual)" : "Normal"}
        </strong>
      </div>
    </div>
  );
}

function MetricTooltip({ active, payload, metricLabel }) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const row = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <div className="tooltip-time">{row.label}</div>
      <div>
        Service: <strong>{formatServiceName(row.metricServiceId || row.serviceId)}</strong>
      </div>
      <div>
        {metricLabel}: <strong>{formatCompactNumber(row.metricValue)}</strong>
      </div>
    </div>
  );
}

export function ChartsAndAlerts({
  timeline,
  anomalies,
  selectedAnomalyId,
  onCheckCause,
}) {
  const [service, setService] = useState("all");
  const [metric, setMetric] = useState("");

  const services = timeline?.services || [];
  const points = timeline?.points || [];
  const injectMs = timeline?.inject_time ? timeline.inject_time * 1000 : null;

  useEffect(() => {
    setService("all");
    setMetric("");
  }, [timeline?.run_id]);

  // Count how many alerts each service had for simple 1-click filter pills
  const alertCountsByService = useMemo(() => {
    const counts = new Map();
    for (const anom of anomalies) {
      counts.set(anom.service_id, (counts.get(anom.service_id) || 0) + 1);
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [anomalies]);

  const metrics = useMemo(() => {
    const keys = new Set();
    for (const pt of points) {
      if (service === "all" || pt.service_id === service) {
        Object.keys(pt.feature_context || {}).forEach((k) => keys.add(k));
      }
    }
    return Array.from(keys).sort();
  }, [points, service]);

  useEffect(() => {
    if (metrics.length > 0 && !metrics.includes(metric)) {
      const preferred =
        metrics.find((m) => m.includes("cpu_mean")) ||
        metrics.find((m) => m.includes("cpu")) ||
        metrics.find((m) => m.includes("latency")) ||
        metrics[0];
      setMetric(preferred);
    }
  }, [metrics, metric]);

  const chartData = useMemo(() => {
    if (points.length === 0) {
      return [];
    }

    if (service !== "all") {
      return points
        .filter((p) => p.service_id === service)
        .map((p) => ({
          startTime: p.start_time,
          label: formatShortTime(p.start_time),
          serviceId: p.service_id,
          metricServiceId: p.service_id,
          score: p.anomaly_score,
          isAnomaly: p.is_anomaly,
          metricValue: metric && p.feature_context ? p.feature_context[metric] ?? null : null,
        }));
    }

    const byTime = new Map();
    for (const pt of points) {
      const existing = byTime.get(pt.start_time);
      const val = metric && pt.feature_context ? pt.feature_context[metric] ?? null : null;
      if (!existing) {
        byTime.set(pt.start_time, {
          startTime: pt.start_time,
          label: formatShortTime(pt.start_time),
          serviceId: pt.service_id,
          metricServiceId: val !== null ? pt.service_id : null,
          score: pt.anomaly_score,
          isAnomaly: pt.is_anomaly,
          metricValue: val,
        });
      } else {
        if (pt.anomaly_score > existing.score) {
          existing.score = pt.anomaly_score;
          existing.serviceId = pt.service_id;
        }
        if (pt.is_anomaly) {
          existing.isAnomaly = true;
        }
        if (val !== null && (existing.metricValue === null || val > existing.metricValue)) {
          existing.metricValue = val;
          existing.metricServiceId = pt.service_id;
        }
      }
    }
    return Array.from(byTime.values());
  }, [points, service, metric]);

  const injectLabel = useMemo(() => {
    if (!injectMs || chartData.length === 0) {
      return null;
    }
    let closest = null;
    let minDiff = Infinity;
    for (const row of chartData) {
      const diff = Math.abs(new Date(row.startTime).getTime() - injectMs);
      if (diff < minDiff) {
        minDiff = diff;
        closest = row.label;
      }
    }
    return closest;
  }, [injectMs, chartData]);

  const filteredAlerts = useMemo(() => {
    if (service === "all") {
      return anomalies;
    }
    return anomalies.filter((a) => a.service_id === service);
  }, [anomalies, service]);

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

  function getTimingBadge(startTime) {
    if (!injectMs || !startTime) {
      return null;
    }
    const ts = new Date(startTime).getTime();
    if (Number.isNaN(ts)) {
      return null;
    }
    return ts >= injectMs ? (
      <span className="badge badge-err">After fault</span>
    ) : (
      <span className="badge badge-neutral">Before fault</span>
    );
  }

  return (
    <div className="stack">
      <section className="card">
        <div className="info-box" style={{ marginBottom: "14px" }}>
          <strong>How to read these charts:</strong>{" "}
          The <strong>blue line</strong> shows how unusual the system is over time (higher = more unusual).{" "}
          <strong>Red dots</strong> mark detected alerts.{" "}
          {injectLabel
            ? "The orange dashed line marks when the fault started."
            : ""}
        </div>

        <div className="row-between">
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              Charts: {service === "all" ? "All Services (Highest Score)" : formatServiceName(service)}
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Click a service button below to focus on one service, or switch the measurement on the right.
            </p>
          </div>

          <div className="filter-row">
            <label className="inline-field">
              <span>Service</span>
              <select value={service} onChange={(e) => setService(e.target.value)}>
                <option value="all">All Services (Peak)</option>
                {services.map((svc) => (
                  <option key={svc} value={svc}>
                    {formatServiceName(svc)}
                  </option>
                ))}
              </select>
            </label>

            <label className="inline-field">
              <span>Measurement</span>
              <select
                value={metric}
                onChange={(e) => setMetric(e.target.value)}
                disabled={metrics.length === 0}
              >
                {metrics.length === 0 ? (
                  <option value="">No measurements</option>
                ) : (
                  metrics.map((m) => (
                    <option key={m} value={m}>
                      {formatMetricName(m)}
                    </option>
                  ))
                )}
              </select>
            </label>
          </div>
        </div>

        {alertCountsByService.length > 0 ? (
          <div className="chip-row" style={{ marginTop: "12px" }}>
            <button
              type="button"
              className={service === "all" ? "pill-btn pill-btn-active" : "pill-btn"}
              onClick={() => setService("all")}
            >
              All ({anomalies.length} alerts)
            </button>
            {alertCountsByService.map(([svc, count]) => (
              <button
                key={svc}
                type="button"
                className={service === svc ? "pill-btn pill-btn-active" : "pill-btn"}
                onClick={() => setService(svc)}
              >
                {formatServiceName(svc)} ({count})
              </button>
            ))}
          </div>
        ) : null}

        {chartData.length === 0 ? (
          <p className="muted" style={{ marginTop: "14px" }}>
            Run an analysis first to view charts.
          </p>
        ) : (
          <div className="charts-grid">
            <div className="chart-box">
              <h3 className="chart-title">1. Anomaly Score (Higher = More Unusual)</h3>
              <p className="chart-help">
                Normal windows stay low; red dots show windows flagged as alerts.
              </p>
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={28} />
                  <YAxis tick={{ fontSize: 11 }} width={44} />
                  <Tooltip content={<ScoreTooltip />} />
                  {injectLabel ? (
                    <ReferenceLine
                      x={injectLabel}
                      stroke="#d97706"
                      strokeDasharray="4 4"
                      label={{ value: "Fault Started", position: "top", fill: "#b45309", fontSize: 11 }}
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
              <h3 className="chart-title">2. {formatMetricName(metric)}</h3>
              <p className="chart-help">
                Actual measured value over time. Look for sudden spikes or drops.
              </p>
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} minTickGap={28} />
                  <YAxis
                    tick={{ fontSize: 11 }}
                    tickFormatter={formatCompactNumber}
                    width={54}
                  />
                  <Tooltip content={<MetricTooltip metricLabel={formatMetricName(metric)} />} />
                  {injectLabel ? (
                    <ReferenceLine x={injectLabel} stroke="#d97706" strokeDasharray="4 4" />
                  ) : null}
                  <Line
                    type="monotone"
                    dataKey="metricValue"
                    name={formatMetricName(metric)}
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
        <div className="row-between" style={{ marginBottom: "10px" }}>
          <div>
            <h3 className="card-title" style={{ marginBottom: "2px" }}>
              Alerts Detected ({filteredAlerts.length})
            </h3>
            <p className="muted" style={{ margin: 0 }}>
              Click <strong>Why did this happen?</strong> on any alert to see the ranked root cause.
            </p>
          </div>
        </div>

        {filteredAlerts.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            No alerts found for this filter.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time Window</th>
                  <th>Service</th>
                  {injectMs ? <th>Timing</th> : null}
                  <th>Anomaly Score</th>
                  <th>Key Observation</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredAlerts.map((anom) => {
                  const active = anom.anomaly_id === selectedAnomalyId;
                  const topClue = Object.entries(anom.feature_context || {}).find(
                    ([k, v]) => v !== null && (k.includes("cpu") || k.includes("latency") || k.includes("error") || k.includes("mem"))
                  ) || Object.entries(anom.feature_context || {}).find(([, v]) => v !== null);

                  return (
                    <tr key={anom.anomaly_id} className={active ? "row-active" : ""}>
                      <td>
                        {formatShortTime(anom.start_time)} – {formatShortTime(anom.end_time)}
                      </td>
                      <td>
                        <strong>{formatServiceName(anom.service_id)}</strong>
                      </td>
                      {injectMs ? <td>{getTimingBadge(anom.start_time)}</td> : null}
                      <td>
                        <strong>{formatNumber(anom.anomaly_score, 3)}</strong>
                      </td>
                      <td className="muted">
                        {topClue
                          ? `${formatMetricName(topClue[0])}: ${formatCompactNumber(topClue[1])}`
                          : "—"}
                      </td>
                      <td>
                        <button
                          type="button"
                          className={active ? "btn-primary" : "btn-outline"}
                          onClick={() => onCheckCause(anom.anomaly_id)}
                        >
                          Why did this happen?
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
