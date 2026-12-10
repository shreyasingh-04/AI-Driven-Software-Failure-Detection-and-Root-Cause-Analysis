
# Dataset Notes & Verification Findings (`RCAEval — RE2-OB`)

> **Status:** Pilot inspection completed by Member 1 on 6 real `RE2-OB` failure cases. Raw telemetry files are stored locally under `data/raw/rcaeval/RE2-OB/` (git-ignored).

## Candidate Evaluation Summary

- **Selected Primary Target:** **RCAEval** (`RE2-OB` — Online Boutique multi-source suite: metrics, logs, traces, `inject_time.txt`).
- **Deferred Secondary Candidate:** **AnoMod** (`10.5281/zenodo.18342898`), deferred due to heterogeneous raw formats (API payloads, `gcov`/`JaCoCo` coverage reports) that add unnecessary parsing complexity for the initial implementation.
---

## 1. Dataset Source & License

- **Benchmark Name:** RCAEval (*A Benchmark for Root Cause Analysis of Microservice Systems with Telemetry Data*, WWW 2025)
- **Primary Download Mirror (Parquet):** [Hugging Face — `phamquiluan/RCAEval`](https://huggingface.co/datasets/phamquiluan/RCAEval)
- **Official Code & Documentation:** [GitHub — `phamquiluan/RCAEval`](https://github.com/phamquiluan/RCAEval)
- **Unmodified Raw Archives:** [Zenodo (14590730)](https://zenodo.org/records/14590730) and [Figshare (31048672)](https://figshare.com/articles/dataset/RCAEval_A_Benchmark_for_Root_Cause_Analysis_of_Microservice_Systems/31048672)
- **Verified License:** **MIT License** (verified in the Hugging Face dataset card metadata `license: mit` and official repository)
- **Deferred Secondary Candidate:** **AnoMod** (`10.5281/zenodo.18342898`), deferred until the primary end-to-end RCAEval pipeline is complete.

---

## 2. Dataset Description (`RE2-OB` — Online Boutique)

- **System Under Test:** Online Boutique (`ob`), a cloud-native microservice e-commerce application.
- **Full `RE2-OB` Suite Size (verified via `cases.parquet`):** **90 failure cases**
  - **5 Root-Cause Services (18 cases each):** `checkoutservice`, `currencyservice`, `emailservice`, `productcatalogservice`, `recommendationservice`
  - **6 Fault Types (15 cases each):** `cpu`, `mem`, `disk`, `delay`, `loss`, `socket`
  - **Repetitions:** `1`, `2`, `3` per `(service, fault)` pair
- **Case Window Duration:** **24.0 minutes** per case (`1441` metric timesteps at **1-second** intervals: `720` normal timesteps before `inject_time` and `721` faulty timesteps at/after `inject_time`).

---

## 3. Selected Pilot Cases (6 Cases)

To cover all **6 fault types** and all **5 root-cause services** while keeping local storage lightweight (~57 MB total across 24 files), the following 6 real cases were downloaded and inspected:

| Pilot Case ID | Root-Cause Service | Fault Type | Fault Description (from `cases.parquet`) | Repetition | `inject_time` (Unix s) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `re2ob_checkoutservice_cpu_1` | `checkoutservice` | `cpu` | CPU stress | 1 | `1705354566` |
| `re2ob_checkoutservice_disk_1` | `checkoutservice` | `disk` | disk I/O stress | 1 | `1705373910` |
| `re2ob_currencyservice_mem_1` | `currencyservice` | `mem` | memory stress | 1 | `1705464519` |
| `re2ob_emailservice_delay_1` | `emailservice` | `delay` | network delay | 1 | `1705733346` |
| `re2ob_productcatalogservice_loss_1` | `productcatalogservice` | `loss` | network packet loss | 1 | `1705342830` |
| `re2ob_recommendationservice_socket_1` | `recommendationservice` | `socket` | socket exhaustion | 1 | `1705398242` |

---

## 4. Download Instructions

Using Python with `huggingface_hub` installed (run from the repository root):

```python
from pathlib import Path
from huggingface_hub import snapshot_download

pilot_cases = [
    "re2ob_checkoutservice_cpu_1",
    "re2ob_checkoutservice_disk_1",
    "re2ob_currencyservice_mem_1",
    "re2ob_emailservice_delay_1",
    "re2ob_productcatalogservice_loss_1",
    "re2ob_recommendationservice_socket_1",
]

target_dir = Path("data/raw/rcaeval/RE2-OB")
target_dir.mkdir(parents=True, exist_ok=True)

snapshot_download(
    repo_id="phamquiluan/RCAEval",
    repo_type="dataset",
    allow_patterns=[f"{case_id}/*" for case_id in pilot_cases],
    local_dir=str(target_dir),
)
```

---

## 5. Verified Directory Structure

```text
data/raw/rcaeval/RE2-OB/
├── re2ob_checkoutservice_cpu_1/
│   ├── inject_time.txt
│   ├── logs.parquet
│   ├── metrics.parquet
│   └── traces.parquet
├── re2ob_checkoutservice_disk_1/
│   └── ...
├── re2ob_currencyservice_mem_1/
│   └── ...
├── re2ob_emailservice_delay_1/
│   └── ...
├── re2ob_productcatalogservice_loss_1/
│   └── ...
└── re2ob_recommendationservice_socket_1/
    └── ...
```

---

## 6. Available vs. Missing Signals & Ground Truth

### Available Signals (All 6 Pilot Cases)
- **`metrics.parquet`:** Wide table (`1441` rows × `71` to `75` columns) with `time` (Unix seconds, `int64`, 1-second step) and `<service>_<metric>` (`float64`) columns covering `cpu`, `mem`, `diskio`, `socket`, `workload`, `error`, `latency-50`, and `latency-90`.
- **`logs.parquet`:** Long-format application logs (`117,601` to `178,258` rows × `3` columns: `timestamp`, `container_name`, `message`).
- **`traces.parquet`:** Distributed span records (`254,889` to `406,121` rows × `11` columns: `time`, `traceID`, `spanID`, `serviceName`, `methodName`, `operationName`, `parentSpanID`, `startTimeMillis`, `startTime`, `duration`, `statusCode`).
- **`inject_time.txt`:** Plain-text Unix timestamp (seconds) marking fault onset.
- **Root-Cause Labels:** Encoded in the directory name `re2ob_<root_cause_service>_<fault>_<repetition>` (also summarized in `cases.parquet` on Hugging Face). Member 1's loader keeps `ground_truth` strictly separated from `telemetry` inputs to prevent data leakage.

### Missing / Partial Signals Observed
- **`root_cause.txt`:** Not present in any `RE2-OB` case (`has_root_cause_file = False` for all 90 `RE2-OB` cases in `cases.parquet`).
- **Per-Case Metric Column Variation:** `metrics.parquet` has between **70 and 74** metric columns (71–75 total columns with `time`) depending on the case—not all services emit `diskio` or `error` series in every run (e.g., `checkoutservice_diskio` is present in `re2ob_checkoutservice_disk_1` but absent in the other 5 pilot cases; `productcatalogservice_error` is absent in `re2ob_currencyservice_mem_1`, `re2ob_emailservice_delay_1`, and `re2ob_recommendationservice_socket_1`).
- **Missing Services in `traces.parquet`:** Only 7 services appear in `traces.serviceName` (`frontendservice`, `productcatalogservice`, `currencyservice`, `recommendationservice`, `checkoutservice`, `emailservice`, `paymentservice`). `cartservice`, `adservice`, `shippingservice`, `redis`, and `frontend-external` do not appear as `serviceName` in the inspected trace spans.
- **Missing `productcatalogservice` Logs in 5 of 6 Cases:** `productcatalogservice` appears in `logs.container_name` only in `re2ob_productcatalogservice_loss_1` (35 rows), and has 0 log rows in the other 5 pilot cases.
- **Null Span Attributes in `traces.parquet`:** `parentSpanID` is `<NA>` on root spans (~6.0–6.7% of rows), and `methodName` + `statusCode` are `<NA>` on `operationName == "frontend"` spans (~4.7–5.0% of rows).

---

## 7. Known Limitations & Downstream Notes (Members 2–4)

1. **Service Identifier Naming Mismatch Across Modalities:**
   - Metrics use `frontend` and `frontend-external` (`<service>_<metric>`).
   - Logs use `container_name == "frontend"`.
   - Traces use `serviceName == "frontendservice"`.
   - Member 2 / Member 4 must handle `frontend` ↔ `frontendservice` mapping explicitly without silently merging `frontend-external` unless intended.
2. **Trace Timestamp Columns (`time` vs `startTimeMillis` vs `startTime`):**
   - In `RE2-OB` `traces.parquet`, `time` is a UTC `"HH:MM"` string (e.g., `"21:24"`), **not** Unix epoch seconds.
   - `startTimeMillis` (Unix ms) is monotonically increasing across all 6 cases, whereas `startTime` (Unix µs) is **not** strictly monotonically increasing within the same millisecond (`is_monotonic_increasing == False`).
3. **High Exact-Duplicate Row Rate in `logs.parquet`:**
   - Because `logs.timestamp` is recorded at 1-second precision and messages repeat within a second (e.g., `"conversion request successful"`, `"request started"`), `65.4%–66.8%` of log rows are exact `(timestamp, container_name, message)` duplicates. Member 1 preserves and reports these duplicates; Member 2 must decide whether to aggregate counts per second rather than deduplicating away repeated request logs.
4. **Metrics Missingness:**
   - Hugging Face `RCAEval` stores raw unioned timestamps without forward-fill or interpolation (`null` cells mark unobserved timesteps). Notably, `re2ob_productcatalogservice_loss_1` has `816` missing values in `productcatalogservice_error` and `re2ob_checkoutservice_disk_1` has `748` missing values in `checkoutservice_diskio`.
5. **Non-Zero gRPC Status Codes Observed in Traces:**
   - Non-zero `statusCode` values (`2`, `4`, `13`, `14`) were observed in `re2ob_productcatalogservice_loss_1`; all other 5 pilot cases had only `0` and `<NA>`.
