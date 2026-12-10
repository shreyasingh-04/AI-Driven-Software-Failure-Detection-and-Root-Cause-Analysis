import { useState } from "react";
import { formatTimestamp } from "../utils/formatters";

export function DatasetPanel({ datasets, submitting, onRegister }) {
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [sourcePath, setSourcePath] = useState("data/raw/rcaeval/RE2-OB");
  const [description, setDescription] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    if (!id.trim() || !name.trim() || !sourcePath.trim()) {
      return;
    }
    const ok = await onRegister({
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
    <div className="rca-workspace-grid">
      <section className="card">
        <h2 className="card-title">Register Custom Dataset</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Cases inside <code>data/raw/rcaeval/</code> are discovered automatically. Use this form to register an additional local telemetry path.
        </p>
        <form className="form-grid" onSubmit={handleSubmit}>
          <label>
            Dataset ID
            <input
              type="text"
              placeholder="e.g. rcaeval_re2_ob_custom"
              value={id}
              onChange={(e) => setId(e.target.value)}
              required
            />
          </label>
          <label>
            Display Name
            <input
              type="text"
              placeholder="e.g. RCAEval Custom Subset"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <label>
            Local Path
            <input
              type="text"
              value={sourcePath}
              onChange={(e) => setSourcePath(e.target.value)}
              required
            />
          </label>
          <label>
            Description (optional)
            <input
              type="text"
              placeholder="Notes about signals or cases"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? "Saving..." : "Register Dataset"}
          </button>
        </form>
      </section>

      <section className="card">
        <h2 className="card-title">Available Datasets ({datasets.length})</h2>
        {datasets.length === 0 ? (
          <p className="muted">
            No datasets discovered or registered yet. Place pilot files under <code>data/raw/rcaeval/</code> or register a path.
          </p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Source Path</th>
                  <th>Added</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((dataset) => (
                  <tr key={dataset.id}>
                    <td>
                      <code>{dataset.id}</code>
                    </td>
                    <td>{dataset.name}</td>
                    <td>
                      <code>{dataset.source_path}</code>
                    </td>
                    <td>{formatTimestamp(dataset.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
