"""CLI helper to run Member 1 dataset ingestion and validation from the terminal."""

from __future__ import annotations

import argparse
import json

from pipeline.ingestion.loader import load_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Load and validate an RCAEval dataset.")
    parser.add_argument(
        "dataset_id",
        nargs="?",
        default="RE2-OB",
        help="Dataset identifier or directory path (default: RE2-OB)",
    )
    args = parser.parse_args()

    result = load_dataset(args.dataset_id)
    summary = {
        "dataset_id": result["dataset_id"],
        "dataset_path": result["dataset_path"],
        "case_ids": result["case_ids"],
        "is_valid": result["validation_summary"]["is_valid"],
        "case_count": result["validation_summary"]["case_count"],
        "valid_case_count": result["validation_summary"]["valid_case_count"],
        "warning_count": len(result["validation_summary"]["warnings"]),
        "error_count": len(result["validation_summary"]["errors"]),
        "ground_truth": result["ground_truth"],
        "row_counts": {
            cid: result["cases"][cid]["metadata"]["row_counts"]
            for cid in result["case_ids"]
        },
        "column_counts": {
            cid: result["cases"][cid]["metadata"]["column_counts"]
            for cid in result["case_ids"]
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
