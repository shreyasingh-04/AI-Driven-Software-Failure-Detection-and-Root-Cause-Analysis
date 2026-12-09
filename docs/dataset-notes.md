# Dataset Notes & Open Decisions

> **Status:** Pending pilot inspection by Member 1 and Member 2.

## Candidate Evaluation Summary

- **Selected Primary Target:** **RCAEval** (`RE2-OB` — Online Boutique multi-source suite: metrics, logs, traces, `inject_time.txt`).
- **Deferred Secondary Candidate:** **AnoMod** (`10.5281/zenodo.18342898`), deferred due to heterogeneous raw formats (API payloads, `gcov`/`JaCoCo` coverage reports) that add unnecessary parsing complexity for the initial implementation.

---

## Decisions to Verify on Real `RE2-OB` Pilot Data

1. Exact file format in downloaded pilot (`*.parquet` vs `*.csv`).
2. Exact columns present in `metrics`, `logs`, and `traces`.
3. Timestamp format, precision, and timezone assumptions across signals.
4. Service identifier consistency across metrics, logs, and traces.
5. Fault-injection onset (`inject_time.txt`) and label granularity for detection/RCA evaluation.
6. Whether service topology can be reliably inferred from `traces` span parent/child relationships.
7. Appropriate aggregation window size (e.g., `1min` vs `15s` / `30s`) based on sampling frequency.
8. Missingness, duplicates, and out-of-order observations observed in the pilot cases.
