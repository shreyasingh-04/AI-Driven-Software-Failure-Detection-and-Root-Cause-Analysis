import { formatMissingSignalLabel, formatPercent } from "../utils/formatters";

function buildSimpleNotes(quality) {
  const notes = quality?.notes || [];
  const simple = [];

  if (quality?.duplicate_count > 0) {
    simple.push(
      `Kept ${quality.duplicate_count.toLocaleString()} repeated log rows (multiple events happened in the same second).`
    );
  }
  if (quality?.parse_errors > 0) {
    simple.push(
      `Skipped ${quality.parse_errors} unreadable entries safely without crashing.`
    );
  } else {
    simple.push("All timestamps and numbers loaded cleanly with 0 format errors.");
  }
  if (notes.some((n) => n.includes("frontendservice"))) {
    simple.push("Matched trace name 'frontendservice' to 'frontend' so all signals line up.");
  }
  if (notes.some((n) => n.includes("root span"))) {
    simple.push("Kept incomplete trace fields blank instead of guessing missing values.");
  }
  simple.push("Missing metrics were left blank (never replaced with zero).");
  simple.push("Actual fault labels were kept separate so detection stays unbiased.");

  return simple;
}

export function DataHealth({ quality }) {
  if (!quality) {
    return (
      <section className="card empty-card">
        <h2 className="card-title">Data Health</h2>
        <p className="muted" style={{ margin: 0 }}>
          Run an analysis to check if any telemetry data was missing or skipped.
        </p>
      </section>
    );
  }

  const missingEntries = Object.entries(quality.missingness || {});
  const simpleNotes = buildSimpleNotes(quality);
  const rawNotes = quality.notes || [];

  return (
    <div className="stack">
      <section className="card">
        <h2 className="card-title" style={{ marginBottom: "4px" }}>
          Data Health
        </h2>
        <p className="muted" style={{ marginTop: 0, marginBottom: "12px" }}>
          Quick check of how clean and complete the input files were for this run.
        </p>

        <div className="stat-grid">
          <div className="stat-box">
            <span className="stat-label">Format Errors</span>
            <strong className="stat-value">{quality.parse_errors ?? 0}</strong>
            <span className="stat-sub">Unreadable rows</span>
          </div>
          <div className="stat-box">
            <span className="stat-label">Repeated Logs</span>
            <strong className="stat-value">
              {(quality.duplicate_count ?? 0).toLocaleString()}
            </strong>
            <span className="stat-sub">Same-second log events kept</span>
          </div>
          <div className="stat-box">
            <span className="stat-label">Out-of-Order Events</span>
            <strong className="stat-value">
              {(quality.out_of_order_count ?? 0).toLocaleString()}
            </strong>
            <span className="stat-sub">Sorted automatically</span>
          </div>
          <div className="stat-box">
            <span className="stat-label">Unavailable Signals</span>
            <strong className="stat-value">
              {quality.unavailable_signals?.length
                ? quality.unavailable_signals.join(", ")
                : "None"}
            </strong>
            <span className="stat-sub">All 3 signals checked</span>
          </div>
        </div>
      </section>

      <div className="two-col">
        <section className="card">
          <h3 className="card-title" style={{ marginBottom: "4px" }}>
            Missing Data by Signal
          </h3>
          <p className="muted" style={{ marginTop: 0, marginBottom: "10px" }}>
            Shows how much data was blank (0% = completely full). Some services naturally do not emit logs or traces.
          </p>
          {missingEntries.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              No missingness data recorded.
            </p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>What Was Checked</th>
                    <th>Missing</th>
                    <th>Level</th>
                  </tr>
                </thead>
                <tbody>
                  {missingEntries.map(([key, ratio]) => (
                    <tr key={key}>
                      <td>{formatMissingSignalLabel(key)}</td>
                      <td>
                        <strong>{formatPercent(ratio, 1)}</strong>
                      </td>
                      <td style={{ minWidth: "100px" }}>
                        <div className="bar-track">
                          <div
                            className="bar-fill bar-warn"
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
          <h3 className="card-title" style={{ marginBottom: "4px" }}>
            Data Cleanup Summary
          </h3>
          <p className="muted" style={{ marginTop: 0, marginBottom: "10px" }}>
            How the telemetry files were prepared before running anomaly detection:
          </p>
          <ul className="compact-list">
            {simpleNotes.map((item, idx) => (
              <li key={idx} style={{ marginBottom: "6px" }}>
                {item}
              </li>
            ))}
          </ul>

          {rawNotes.length > 0 ? (
            <details style={{ marginTop: "12px" }}>
              <summary className="muted" style={{ cursor: "pointer" }}>
                Show full technical notes ({rawNotes.length})
              </summary>
              <ul className="compact-list" style={{ marginTop: "8px" }}>
                {rawNotes.map((note, idx) => (
                  <li key={idx} style={{ marginBottom: "4px" }}>
                    {note}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </section>
      </div>
    </div>
  );
}
