import { formatPercent } from "../utils/formatters";

export function DataQualityPanel({ quality }) {
  if (!quality) {
    return (
      <section className="card empty-state-card">
        <h2 className="card-title">Data Quality &amp; Missingness</h2>
        <p className="muted" style={{ margin: 0 }}>
          Select or run an analysis to inspect telemetry missingness, duplicate counts, and preprocessing notes.
        </p>
      </section>
    );
  }

  const missingEntries = Object.entries(quality.missingness || {});

  return (
    <div className="section-stack">
      <section className="card">
        <h2 className="card-title">Data Quality &amp; Missingness Report</h2>

        <div className="kpi-grid">
          <div className="kpi-box">
            <span className="kpi-label">Parse Errors</span>
            <strong className="kpi-value">{quality.parse_errors}</strong>
          </div>
          <div className="kpi-box">
            <span className="kpi-label">Duplicate Rows Observed</span>
            <strong className="kpi-value">
              {(quality.duplicate_count ?? 0).toLocaleString()}
            </strong>
          </div>
          <div className="kpi-box">
            <span className="kpi-label">Out-of-Order Rows</span>
            <strong className="kpi-value">
              {(quality.out_of_order_count ?? 0).toLocaleString()}
            </strong>
          </div>
          <div className="kpi-box">
            <span className="kpi-label">Unavailable Signals</span>
            <strong className="kpi-value">
              {quality.unavailable_signals?.length
                ? quality.unavailable_signals.join(", ")
                : "None"}
            </strong>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <h3 className="card-title">Missingness Breakdown</h3>
          {missingEntries.length === 0 ? (
            <p className="muted" style={{ marginBottom: 0 }}>
              No missingness ratios reported.
            </p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Signal / Scope</th>
                    <th>Missing Ratio</th>
                    <th>Coverage</th>
                  </tr>
                </thead>
                <tbody>
                  {missingEntries.map(([key, ratio]) => (
                    <tr key={key}>
                      <td>
                        <code>{key}</code>
                      </td>
                      <td>{formatPercent(ratio)}</td>
                      <td style={{ minWidth: "120px" }}>
                        <div className="score-bar-track">
                          <div
                            className="score-bar-fill score-bar-warn"
                            style={{ width: `${Math.min(100, Number(ratio) * 100)}%` }}
                          />
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <h3 className="card-title">Preprocessing Audit Notes</h3>
          {(quality.notes || []).length === 0 ? (
            <p className="muted" style={{ marginBottom: 0 }}>
              No preprocessing notes recorded.
            </p>
          ) : (
            <ul className="compact-list">
              {quality.notes.map((note, idx) => (
                <li key={idx} style={{ marginBottom: "6px" }}>
                  {note}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
