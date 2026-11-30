from pathlib import Path
import json

import numpy as np
import pandas as pd
import yaml


IDENTIFIERS = [
    "msname",
    "msinstanceid",
    "nodeid",
]

KEY_COLUMNS = [
    "msname",
    "msinstanceid",
    "timestamp",
]


def main():

    with open("params.yaml") as file:
        config = yaml.safe_load(file)["validation"]

    input_dir = Path(config["input_dir"])
    output_dir = Path(config["output_dir"])

    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load ingested Parquet files

    files = sorted(input_dir.glob("archive_*.parquet"))

    if not files:
        raise ValueError("No ingested files found")

    df = pd.concat(
        [pd.read_parquet(file) for file in files],
        ignore_index=True,
    )

    initial_rows = len(df)

    print(f"Loaded observations: {initial_rows:,}")

    # 2. Normalize identifiers

    for column in IDENTIFIERS:
        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    # 3. Convert numerical columns

    numeric_columns = [
        "timestamp",
        "cpu_utilization",
        "memory_utilization",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        ).astype("float64")

    # 4. Define validation rules

    timestamp = df["timestamp"]

    flags = pd.DataFrame({
        "invalid_identifier": (
            df[IDENTIFIERS].isna().any(axis=1)
        ),

        "invalid_timestamp": (
            ~np.isfinite(timestamp)
            | (timestamp < 0)
            | (timestamp >= 2**63)
            | (timestamp % 1 != 0)
        ),

        "invalid_cpu": (
            ~np.isfinite(df["cpu_utilization"])
            | ~df["cpu_utilization"].between(
                config["cpu_min"],
                config["cpu_max"],
            )
        ),

        "invalid_memory": (
            ~np.isfinite(df["memory_utilization"])
            | ~df["memory_utilization"].between(
                config["memory_min"],
                config["memory_max"],
            )
        ),
    })

    invalid_mask = flags.any(axis=1)

    invalid_rows = int(invalid_mask.sum())

    # 5. Isolate invalid observations

    rejected = df.loc[invalid_mask].join(
        flags.loc[invalid_mask]
    )

    rejected.to_parquet(
        output_dir / "rejected_records.parquet",
        index=False,
    )

    clean = df.loc[~invalid_mask].copy()

    clean["timestamp"] = clean["timestamp"].astype(
        "int64"
    )

    # 6. Remove identical measurements

    before_deduplication = len(clean)

    clean = clean.drop_duplicates()

    duplicates_removed = (
        before_deduplication - len(clean)
    )

    # 7. Detect conflicting measurements

    conflict_mask = clean.duplicated(
        subset=KEY_COLUMNS,
        keep=False,
    )

    conflicting_rows = int(conflict_mask.sum())

    # 8. Analyze temporal intervals

    clean = clean.sort_values(
        KEY_COLUMNS
    ).reset_index(drop=True)

    intervals = (
        clean.groupby(
            ["msname", "msinstanceid"]
        )["timestamp"]
        .diff()
        .dropna()
    )

    expected = config["expected_interval_ms"]

    irregular_intervals = int(
        (intervals != expected).sum()
    )

    temporal_gaps = int(
        (intervals > expected).sum()
    )

    # 9. Generate quality report

    report = {
        "input_files": len(files),
        "initial_rows": initial_rows,

        "invalid_identifiers": int(
            flags["invalid_identifier"].sum()
        ),

        "invalid_timestamps": int(
            flags["invalid_timestamp"].sum()
        ),

        "invalid_cpu": int(
            flags["invalid_cpu"].sum()
        ),

        "invalid_memory": int(
            flags["invalid_memory"].sum()
        ),

        "rejected_rows": invalid_rows,

        "invalid_fraction": (
            invalid_rows / initial_rows
        ),

        "duplicates_removed": int(
            duplicates_removed
        ),

        "conflicting_rows": conflicting_rows,

        "irregular_intervals": irregular_intervals,

        "temporal_gaps": temporal_gaps,

        "validated_rows": len(clean),

        "microservices": int(
            clean["msname"].nunique()
        ),

        "container_instances": int(
            clean[
                ["msname", "msinstanceid"]
            ].drop_duplicates().shape[0]
        ),
    }

    quality_passed = (
        conflicting_rows == 0
        and not clean.empty
        and report["invalid_fraction"]
        <= config["max_invalid_fraction"]
    )

    report["quality_passed"] = quality_passed

    with open(
        output_dir / "quality_report.json",
        "w",
    ) as file:
        json.dump(report, file, indent=4)

    print(json.dumps(report, indent=4))

    # 10. Enforce the quality gate

    if not quality_passed:
        raise ValueError(
            "Data quality validation failed. "
            "Inspect quality_report.json"
        )

    # 11. Export validated dataset

    clean.to_parquet(
        output_dir / "validated.parquet",
        engine="pyarrow",
        compression="snappy",
        index=False,
    )

    print("\nData validation completed successfully.")


if __name__ == "__main__":
    main()