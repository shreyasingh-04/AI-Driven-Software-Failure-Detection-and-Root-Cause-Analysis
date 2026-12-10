# Data Dictionary (`RCAEval — RE2-OB` Pilot Subset)

> **Verified Against:** The 6 downloaded `RE2-OB` pilot cases in `data/raw/rcaeval/RE2-OB/` and official `phamquiluan/RCAEval` source (`docs/CONVERT.md`, `docs/examples/prometheus_queries.json`, `RCAEval/convert/otlp.py`, and Hugging Face dataset card).
>
> Where a column's exact unit or collection query could not be verified directly from the dataset files or official source, it is explicitly marked **`Not yet verified`**.

---

## 1. Metrics (`metrics.parquet`)

Wide-format time-series table sampled every **1 second** (`1441` rows per case; `71–75` columns per case).

| Signal Type | File Name | Column Name / Pattern | Actual Pandas Dtype | Meaning | Example Value | Missing-Value Observations (6 Pilot Cases) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Metrics | `metrics.parquet` | `time` | `int64` | Unix timestamp in seconds (`UTC`, 1-second resolution). | `1705353846` | `0` missing across all 6 cases. |
| Metrics | `metrics.parquet` | `<service>_cpu` | `float64` | Container CPU usage rate (`sum(rate(container_cpu_usage_seconds_total[1m])) * 100` in RCAEval PromQL example; percentage across cores). | `0.6850227764229574` (`adservice_cpu`) | Missing in `re2ob_checkoutservice_cpu_1` (`recommendationservice_cpu`: 1, `redis_cpu`: 1), `re2ob_currencyservice_mem_1` (`recommendationservice_cpu`: 2), `re2ob_recommendationservice_socket_1` (`currencyservice_cpu`: 3). |
| Metrics | `metrics.parquet` | `<service>_mem` | `float64` | Container memory working set in bytes (`container_memory_working_set_bytes`). | `111522000.0` (`adservice_mem`, ~106 MB) | `0` missing across all 6 cases. |
| Metrics | `metrics.parquet` | `<service>_diskio` | `float64` | Disk / filesystem I/O metric per container. Exact PromQL formula & unit (`bytes/s` vs `ops/s`): **Not yet verified** (official `prometheus_queries.json` lists separate read/write bytes queries rather than combined `diskio`). | `75387.7` (`adservice_diskio`) | Only present for active disk I/O services per case (4–8 services). Missing `748` of `1441` rows in `checkoutservice_diskio` (`re2ob_checkoutservice_disk_1`), `46` in `recommendationservice_diskio` (`loss_1`), `2` in `mem_1`, `2` total in `cpu_1`. |
| Metrics | `metrics.parquet` | `<service>_socket` | `float64` | Active container socket count (`container_sockets`). | `4.0` (`adservice_socket`) | `0` missing across all 6 cases. |
| Metrics | `metrics.parquet` | `<service>_workload` | `float64` | Request throughput in requests/second (`rate(istio_requests_total[1m])`). | `14.0` (`adservice_workload`) | `0` missing across all 6 cases. Present for 11 services including `frontend-external`. |
| Metrics | `metrics.parquet` | `<service>_error` | `float64` | HTTP 5xx error request rate in requests/second (`rate(istio_requests_total{response_code=~"5.."}[1m])`). | `0.0` (`currencyservice_error`) | Only present for 2–4 services per case (`currencyservice`, `frontend`, `frontend-external`, `productcatalogservice` depending on case). Missing `816` of `1441` rows in `productcatalogservice_error` (`re2ob_productcatalogservice_loss_1`). |
| Metrics | `metrics.parquet` | `<service>_latency-50` | `float64` | 50th-percentile (median) request latency in seconds (`istio_request_duration_milliseconds_bucket` divided by 1000). | `0.00297111` (`adservice_latency-50`) | Missing `15` rows in `checkoutservice_latency-50` and `12` rows in `emailservice_latency-50` in `re2ob_productcatalogservice_loss_1`; `0` missing in the other 5 cases. |
| Metrics | `metrics.parquet` | `<service>_latency-90` | `float64` | 90th-percentile request latency in seconds (`istio_request_duration_milliseconds_bucket` divided by 1000). | `0.00460449` (`adservice_latency-90`) | Missing `15` rows in `checkoutservice_latency-90` and `12` rows in `emailservice_latency-90` in `re2ob_productcatalogservice_loss_1`; `0` missing in the other 5 cases. |

### Observed `<service>` Prefixes in `metrics.parquet`
`adservice`, `cartservice`, `checkoutservice`, `currencyservice`, `emailservice`, `frontend`, `frontend-external`, `paymentservice`, `productcatalogservice`, `recommendationservice`, `redis`, `shippingservice`.

---

## 2. Logs (`logs.parquet`)

Long-format application log events (`117,601–178,258` rows per case; `3` columns).

| Signal Type | File Name | Column Name | Actual Pandas Dtype | Meaning | Example Value | Missing-Value Observations (6 Pilot Cases) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Logs | `logs.parquet` | `timestamp` | `Int64` | Log event timestamp in Unix seconds (matches `metrics.time` epoch range). | `1705353846` | `0` missing across all 6 cases. |
| Logs | `logs.parquet` | `container_name` | `string` | Kubernetes container / service emitting the log line (`adservice`, `cartservice`, `checkoutservice`, `currencyservice`, `emailservice`, `frontend`, `paymentservice`, `productcatalogservice`, `recommendationservice`, `redis`, `shippingservice`). | `"currencyservice"` | `0` missing across all 6 cases. (`productcatalogservice` only appears in `loss_1`.) |
| Logs | `logs.parquet` | `message` | `string` | Raw application log message text. | `"conversion request successful"` | `0` missing across all 6 cases. |

---

## 3. Traces (`traces.parquet`)

Distributed trace span records (`254,889–406,121` rows per case; `11` columns).

| Signal Type | File Name | Column Name | Actual Pandas Dtype | Meaning | Example Value | Missing-Value Observations (6 Pilot Cases) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Traces | `traces.parquet` | `time` | `string` | UTC clock time formatted as `HH:MM` (derived from span start time). **Not** Unix epoch seconds. | `"21:24"` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `traceID` | `string` | Lowercase hexadecimal distributed trace identifier. | `"46d5d1e1fc25a09db4a81d4d105cee3d"` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `spanID` | `string` | Lowercase hexadecimal span identifier (unique per span). | `"de79080386c4c5c3"` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `serviceName` | `string` | Microservice name emitting the span (`frontendservice`, `productcatalogservice`, `currencyservice`, `recommendationservice`, `checkoutservice`, `emailservice`, `paymentservice`). | `"currencyservice"` | `0` missing across all 6 cases. Note `"frontendservice"` instead of `"frontend"`. |
| Traces | `traces.parquet` | `methodName` | `string` | RPC method name (`rpc.method` attribute in OTLP). | `"Convert"` | Null (`<NA>`) on `12,634–19,092` rows per case (~4.7–5.0%, observed on `operationName == "frontend"` spans). |
| Traces | `traces.parquet` | `operationName` | `string` | Full RPC / HTTP span operation name (e.g., `grpc.hipstershop.CurrencyService/Convert` or `frontend`). | `"grpc.hipstershop.CurrencyService/Convert"` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `parentSpanID` | `string` | Parent span ID linking child spans to callers (`null` for root spans). | `"433c41ba31b519dd"` | Null (`<NA>`) on `17,108–24,662` rows per case (~6.0–6.7%, root spans). |
| Traces | `traces.parquet` | `startTimeMillis` | `Int64` | Span start timestamp in Unix milliseconds (`int64`). Monotonically increasing in all 6 cases. | `1705353846065` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `startTime` | `Int64` | Span start timestamp in Unix microseconds (`int64`). | `1705353846065999` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `duration` | `Int64` | Span duration in microseconds (`(end - start) // 1000` in `RCAEval/convert/otlp.py`). | `186` | `0` missing across all 6 cases. |
| Traces | `traces.parquet` | `statusCode` | `Int64` | gRPC / span status code (`0` = OK; non-zero = error; e.g., `2`, `4`, `13`, `14` observed in `loss_1`). | `0` | Null (`<NA>`) on `12,634–19,092` rows per case (~4.7–5.0%, matching `methodName` nulls on `"frontend"` spans). |

---

## 4. Fault Annotations (`inject_time.txt` & Directory Naming)

| Source | Artifact | Dtype / Format | Meaning | Example Value | Availability |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Fault Injection Onset | `inject_time.txt` | Plain-text integer (`Unix seconds`) | Exact timestamp when the synthetic fault was injected, splitting each case into normal (`t < inject_time`) and faulty (`t >= inject_time`) periods. | `1705354566` | Present in all 6 pilot cases (and all 90 `RE2-OB` cases). |
| Root-Cause Label | Case directory name | `re2ob_<service>_<fault>_<rep>` | Encodes ground-truth `root_cause_service`, `fault_type`, and `repetition`. Kept separate from `telemetry` in `load_dataset()`. | `re2ob_checkoutservice_cpu_1` | Present in all 6 pilot cases (and all 90 `RE2-OB` cases). |
| Root-Cause Text | `root_cause.txt` | Plain text | Detailed root-cause log line (used in some `RE3-SS` cases). | *Not present in `RE2-OB`* | Absent in all 90 `RE2-OB` cases (`has_root_cause_file = False`). |
