import { formatCaseName, formatTimestamp } from "../utils/formatters";

import { useState } from "react";

export function Datasets({ datasets, submitting, onAdd }) {
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [sourcePath, setSourcePath] = useState("data/raw/rcaeval/RE2-OB");
  const [description, setDescription] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    if (!id.trim() || !name.trim() || !sourcePath.trim()) {
      return;
    }
    const ok = await onAdd({
      id: id.trim(),
      name: name.trim(),
      source_path: sourcePath.trim(),
      description: description.trim() || null,
    });
    if (ok) {
      setId("");
      setName("");
      setDescription("");
    }
  }

  return (
    <div className="stack">
      <section className="card">
        <div className="row-between" style={{ marginBottom: "8px" }}>
          <div>
            <h2 className="card-title" style={{ marginBottom: "4px" }}>
              Available Scenarios ({datasets.length})
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              These failure cases are loaded from your local <code>data/raw/</code> folder and ready to pick in the top bar.
            </p>
          </div>
        </div>

        {datasets.length === 0 ? (
          <p className="muted" style={{ marginTop: "10px", marginBottom: 0 }}>
            No scenarios found yet.
          </p>
        ) : (
          <div className="table-wrap" style={{ marginTop: "10px" }}>
            <table>
              <thead>
                <tr>
                  <th>Scenario</th>
                  <th>Dataset ID</th>
                  <th>Local Folder</th>
                  <th>Added</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((ds) => (
                  <tr key={ds.id}>
                    <td>
                      <strong>{formatCaseName(ds.id)}</strong>
                    </td>
                    <td>
                      <code>{ds.id}</code>
                    </td>
                    <td className="muted">
                      <code>{ds.source_path}</code>
                    </td>
                    <td>{formatTimestamp(ds.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <details style={{ marginTop: "14px" }}>
          <summary className="muted" style={{ cursor: "pointer", fontWeight: 600 }}>
            + Add a custom dataset folder (optional)
          </summary>
          <form className="form-stack" style={{ marginTop: "12px", maxWidth: "460px" }} onSubmit={handleSubmit}>
            <label>
              Dataset ID
              <input
                type="text"
                placeholder="e.g. my_service_logs"
                value={id}
                onChange={(e) => setId(e.target.value)}
                required
              />
            </label>
            <label>
              Display Name
              <input
                type="text"
                placeholder="e.g. Checkout Service Logs"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </label>
            <label>
              Folder Path
              <input
                type="text"
                value={sourcePath}
                onChange={(e) => setSourcePath(e.target.value)}
                required
              />
            </label>
            <label>
              Notes (optional)
              <input
                type="text"
                placeholder="Short description"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
            <button type="submit" className="btn-primary" disabled={submitting}>
              {submitting ? "Adding..." : "Add Dataset"}
            </button>
          </form>
        </details>
      </section>
    </div>
  );
}
