# Data Directory & Sharing Guide

> **Important:** Raw and processed telemetry files inside `data/raw/` and `data/processed/` are **git-ignored**. Never commit large dataset archives or raw/processed telemetry files to GitHub.

---

## Primary Dataset Target: RCAEval (`RE2-OB` Pilot Subset)

- **Official Source:** [phamquiluan/RCAEval (GitHub)](https://github.com/phamquiluan/RCAEval) (MIT License)
- **Hugging Face Parquet Mirror:** [`phamquiluan/RCAEval`](https://huggingface.co/datasets/phamquiluan/RCAEval)
- **Target Suite:** `RE2-OB` (Online Boutique microservice system — 90 cases total; includes `metrics.parquet`, `logs.parquet`, `traces.parquet`, and `inject_time.txt`)
- **Verified Pilot Subset (6 Cases, ~57 MB total):** Covers all 6 fault types (`cpu`, `disk`, `mem`, `delay`, `loss`, `socket`) and all 5 root-cause services:
  1. `re2ob_checkoutservice_cpu_1` (`checkoutservice` / `cpu`)
  2. `re2ob_checkoutservice_disk_1` (`checkoutservice` / `disk`)
  3. `re2ob_currencyservice_mem_1` (`currencyservice` / `mem`)
  4. `re2ob_emailservice_delay_1` (`emailservice` / `delay`)
  5. `re2ob_productcatalogservice_loss_1` (`productcatalogservice` / `loss`)
  6. `re2ob_recommendationservice_socket_1` (`recommendationservice` / `socket`)

*(Secondary candidate `AnoMod` remains deferred until the first end-to-end milestone works on RCAEval.)*

---

## Expected Local Directory Layout

All five teammates must keep raw data in the same relative path so Member 1's loader (`load_dataset("RE2-OB")`) works identically on every machine:

```text
data/
├── raw/
│   └── rcaeval/
│       └── RE2-OB/
│           ├── re2ob_checkoutservice_cpu_1/
│           │   ├── inject_time.txt
│           │   ├── logs.parquet
│           │   ├── metrics.parquet
│           │   └── traces.parquet
│           ├── re2ob_checkoutservice_disk_1/
│           ├── re2ob_currencyservice_mem_1/
│           ├── re2ob_emailservice_delay_1/
│           ├── re2ob_productcatalogservice_loss_1/
│           └── re2ob_recommendationservice_socket_1/
├── processed/
│   └── <run_or_dataset_id>/
└── README.md
```

---

## Required Dependencies

1. Activate the project virtual environment and install project dependencies from `backend/requirements.txt` (includes `pandas`, `numpy`, `pyarrow`, `pytest`):
   ```powershell
   pip install -r backend\requirements.txt
   ```
2. For Option A (selective download from Hugging Face), also install `huggingface_hub`:
   ```powershell
   pip install huggingface_hub
   ```

---

## How the Team Downloads or Shares the Pilot Dataset

### Option A — Selective Download from Hugging Face (Recommended)

Run this Python snippet from the repository root to download only the 6 verified pilot cases (~57 MB, instead of the full multi-GB dataset):

```python
import shutil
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

# Optional cleanup of Hugging Face local metadata cache inside target_dir
cache_dir = target_dir / ".cache"
if cache_dir.exists():
    shutil.rmtree(cache_dir)
```

### Option B — Shared Zip Archive (Offline Team Sharing)

1. Member 1 zips `data/raw/rcaeval/` and shares the archive with teammates via Google Drive / OneDrive.
2. Teammates extract the archive into `data/raw/` so the final path is `data/raw/rcaeval/RE2-OB/<case_id>/`.

---

## Verification Instructions

After placing the pilot dataset on your machine, verify ingestion and schema validation from the repository root:

```powershell
python -m pipeline.ingestion RE2-OB
```

Expected verification output:
- `"is_valid": true`
- `"case_count": 6` and `"valid_case_count": 6`
- `"error_count": 0`
- All 6 pilot case IDs listed under `"case_ids"`

Also confirm Git ignores all raw files:

```powershell
git status
```

No files inside `data/raw/rcaeval/` should appear as untracked or modified.

For detailed schema findings and data-quality observations, see:
- [docs/dataset-notes.md](../docs/dataset-notes.md)
- [docs/data-dictionary.md](../docs/data-dictionary.md)
- [docs/data-quality-report.md](../docs/data-quality-report.md)
