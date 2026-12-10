# Experiments Log

> **Status:** Initial end-to-end runs executed on the 6 verified `RCAEval` `RE2-OB` pilot cases through `pipeline_service.execute_analysis_run`.

---

## Experiment Configuration

- **Dataset Subset:** `RCAEval` `RE2-OB` (Online Boutique) — 6 pilot cases (`metrics.parquet`, `logs.parquet`, `traces.parquet`, `inject_time.txt`), 24 minutes per case at 1s metric sampling.
- **Preprocessing:** `window_seconds = 60`, UTC epoch-aligned fixed windows (`300` `(service_id, window)` rows across 12 normalized services per case).
- **Topology:** Derived directly from observed `parentSpanID -> spanID` links in `traces.parquet` (`9` unique directed service edges per case).
- **Anomaly Detection Split:** Chronological `train_fraction = 0.45` (pre-injection training window) with default detector parameters (`baseline_zscore` and `isolation_forest`).
- **Evaluation Scope & Limitations:**
  - `RE2-OB` provides case-level fault onset (`inject_time.txt`) and `root_cause_service`, **not** per-service, per-window binary anomaly labels. Therefore, anomaly-detection Precision, Recall, F1-score, FPR, and Detection Delay are **not** reported.
  - RCA Top-1 and Top-3 accuracies below are measured **per detected anomaly window** against the case's `root_cause_service` (`support = anomaly_count`).

---

## Measured End-to-End Pilot Results (`window_seconds = 60`, `train_fraction = 0.45`)

| Case ID | Fault | Root-Cause Service | Records Processed | Detector | Anomalies Detected | Services Affected | RCA Top-1 (per anomaly) | RCA Top-3 (per anomaly) | Runtime (s) |
| :--- | :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `re2ob_checkoutservice_cpu_1` | `cpu` | `checkoutservice` | 564,760 | `baseline_zscore` | 66 | 12 | 0.0606 | 0.4697 | 36.53 |
| `re2ob_checkoutservice_cpu_1` | `cpu` | `checkoutservice` | 564,760 | `isolation_forest` | 94 | 4 | 0.2021 | 0.5532 | 34.76 |
| `re2ob_checkoutservice_disk_1` | `disk` | `checkoutservice` | 563,670 | `baseline_zscore` | 71 | 12 | 0.0141 | 0.1831 | 29.69 |
| `re2ob_checkoutservice_disk_1` | `disk` | `checkoutservice` | 563,670 | `isolation_forest` | 104 | 6 | 0.0385 | 0.3077 | 36.42 |
| `re2ob_currencyservice_mem_1` | `mem` | `currencyservice` | 546,221 | `baseline_zscore` | 134 | 12 | 0.0149 | 0.2313 | 41.65 |
| `re2ob_currencyservice_mem_1` | `mem` | `currencyservice` | 546,221 | `isolation_forest` | 106 | 7 | 0.1038 | 0.5472 | 28.99 |
| `re2ob_emailservice_delay_1` | `delay` | `emailservice` | 585,820 | `baseline_zscore` | 73 | 12 | 0.2603 | 0.4795 | 23.09 |
| `re2ob_emailservice_delay_1` | `delay` | `emailservice` | 585,820 | `isolation_forest` | 119 | 7 | 0.1597 | 0.3950 | 35.70 |
| `re2ob_productcatalogservice_loss_1` | `loss` | `productcatalogservice` | 373,931 | `baseline_zscore` | 161 | 12 | 0.3292 | 0.6646 | 51.33 |
| `re2ob_productcatalogservice_loss_1` | `loss` | `productcatalogservice` | 373,931 | `isolation_forest` | 131 | 8 | 0.4962 | 0.7481 | 35.53 |
| `re2ob_recommendationservice_socket_1` | `socket` | `recommendationservice` | 437,184 | `baseline_zscore` | 110 | 11 | 0.0000 | 0.2273 | 32.64 |
| `re2ob_recommendationservice_socket_1` | `socket` | `recommendationservice` | 437,184 | `isolation_forest` | 124 | 6 | 0.0726 | 0.3306 | 42.89 |

---

## Key Observations & Limitations

1. **Detector Selectivity:** `isolation_forest` flagged fewer affected services (`4–8` services per case) than `baseline_zscore` (`11–12` services per case) and yielded higher per-anomaly RCA Top-1/Top-3 accuracy on 5 of the 6 pilot cases (`cpu`, `disk`, `mem`, `loss`, `socket`), while `baseline_zscore` scored higher on `emailservice_delay_1`.
2. **Baseline Warnings:** Across all 6 cases, `baseline_zscore` reported zero-variance training scales on sparse/constant features (e.g., `log_error_keyword_count`, `metric_diskio_*`, `metric_error_*`, `trace_error_status_count`) and global fallback scaling when per-service pre-injection history windows were limited.
3. **Missingness Imputation:** `isolation_forest` applied training-split median imputation for partial missing feature cells while flagging original `NaN` values in `feature_context`.
4. **Trace Coverage Gap:** As documented in [docs/dataset-notes.md](dataset-notes.md), `traces.parquet` covers 7 services in `RE2-OB`, yielding `9` directed dependency edges; services absent from trace spans (`cartservice`, `adservice`, `shippingservice`, `redis`, `frontend-external`) receive no graph edges.
5. **Next Experimental Steps:** Evaluate `30s` windows, case-level RCA candidate aggregation across anomaly windows, and the remaining `RE2-OB` cases beyond the 6-case pilot.

---

## Member 3 Isolated Detector Evaluation (`min_relative_std=0.02`, `per_service_scaling=True`)

After the initial end-to-end runs above, two real-telemetry edge cases were addressed in `pipeline/anomaly_detection/`:
- Added `min_relative_std=0.02` in `baseline_zscore` so high-magnitude, low-jitter metrics (such as memory in bytes at `~43.7M` with `~2.1 KB` training std) do not trigger extreme `z > 60` false positives on normal `0.3%` fluctuations.
- Added `per_service_scaling=True` (fitted strictly on training rows) in `isolation_forest` so low-latency services (e.g., `emailservice` baseline p90 `~4.6 ms`) are not masked by high-latency services (e.g., `checkoutservice` baseline p90 `~800 ms`).

### Setup (`split_timestamp = inject_time - 180s`, `window_seconds = 60`)

- **Evaluation Slice:** `180` `(service, window)` rows per case (`24` pre-injection normal rows across `2` timestamps + `156` post-injection rows across `13` timestamps, `13` of which belong to `root_cause_service`).
- **Caveat:** Using `(root_cause_service, window_end > inject_time)` as a proxy target treats legitimate cascading symptom detections on downstream/upstream services as false positives, so precision below is conservative.

| Case ID | Detector | Total Anoms | Pre-Eval Row FP | Post-Eval Window TP | `rc_service` Hits | `rc_service` Precision | `rc_service` Recall | `rc_service` F1 | Delay (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `re2ob_checkoutservice_cpu_1` | `baseline_zscore` | 41 | 2 / 24 | 13 / 13 | 13 / 13 | 0.32 | 1.00 | 0.48 | 0.0 |
| `re2ob_checkoutservice_cpu_1` | `isolation_forest` | 35 | 1 / 24 | 13 / 13 | 13 / 13 | 0.45 | 1.00 | 0.62 | 0.0 |
| `re2ob_checkoutservice_disk_1` | `baseline_zscore` | 41 | 3 / 24 | 13 / 13 | 13 / 13 | 0.32 | 1.00 | 0.48 | 0.0 |
| `re2ob_checkoutservice_disk_1` | `isolation_forest` | 34 | 0 / 24 | 13 / 13 | 13 / 13 | 0.46 | 1.00 | 0.63 | 0.0 |
| `re2ob_currencyservice_mem_1` | `baseline_zscore` | 120 | 1 / 24 | 13 / 13 | 13 / 13 | 0.11 | 1.00 | 0.20 | 0.0 |
| `re2ob_currencyservice_mem_1` | `isolation_forest` | 88 | 0 / 24 | 13 / 13 | 13 / 13 | 0.16 | 1.00 | 0.27 | 0.0 |
| `re2ob_emailservice_delay_1` | `baseline_zscore` | 48 | 0 / 24 | 13 / 13 | 13 / 13 | 0.27 | 1.00 | 0.43 | 0.0 |
| `re2ob_emailservice_delay_1` | `isolation_forest` | 43 | 1 / 24 | 13 / 13 | 9 / 13 | 0.24 | 0.69 | 0.36 | 0.0 |
| `re2ob_productcatalogservice_loss_1` | `baseline_zscore` | 159 | 7 / 24 | 13 / 13 | 13 / 13 | 0.08 | 1.00 | 0.15 | 0.0 |
| `re2ob_productcatalogservice_loss_1` | `isolation_forest` | 133 | 3 / 24 | 13 / 13 | 13 / 13 | 0.10 | 1.00 | 0.19 | 0.0 |
| `re2ob_recommendationservice_socket_1` | `baseline_zscore` | 89 | 4 / 24 | 13 / 13 | 13 / 13 | 0.15 | 1.00 | 0.25 | 0.0 |
| `re2ob_recommendationservice_socket_1` | `isolation_forest` | 64 | 0 / 24 | 13 / 13 | 13 / 13 | 0.22 | 1.00 | 0.37 | 0.0 |

