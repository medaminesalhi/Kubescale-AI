
from pathlib import Path
import json

import pandas as pd
import yaml


def main():

    with open("params.yaml") as file:
        config = yaml.safe_load(file)["split"]

    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(config["input_file"])

    timeline = pd.read_parquet(
        config["timeline_file"],
        columns=["timestamp"],
    )

    df = df.sort_values(
        ["timestamp", "msname"]
    ).reset_index(drop=True)

    # Calculate common chronological boundaries.

    origin = int(timeline["timestamp"].min())

    train_end = (
        origin + config["train_minutes"] * 60000
    )

    validation_end = (
        train_end
        + config["validation_minutes"] * 60000
    )

    # Prevent targets from crossing split boundaries.

    train = df.loc[
        (df["timestamp"] < train_end)
        & (df["target_timestamp"] < train_end)
    ]

    validation = df.loc[
        (df["timestamp"] >= train_end)
        & (df["timestamp"] < validation_end)
        & (df["target_timestamp"] < validation_end)
    ]

    test = df.loc[
        df["timestamp"] >= validation_end
    ]

    datasets = {
        "train": train,
        "validation": validation,
        "test": test,
    }

    report = {
        "input_rows": len(df),
        "train_end_timestamp": train_end,
        "validation_end_timestamp": validation_end,
        "excluded_boundary_rows": (
            len(df)
            - len(train)
            - len(validation)
            - len(test)
        ),
    }

    for name, dataset in datasets.items():

        if dataset.empty:
            raise ValueError(f"{name} dataset is empty")

        dataset.to_parquet(
            output_dir / f"{name}.parquet",
            index=False,
            compression="snappy",
        )

        report[name] = {
            "rows": len(dataset),
            "microservices": int(
                dataset["msname"].nunique()
            ),
            "first_timestamp": int(
                dataset["timestamp"].min()
            ),
            "last_timestamp": int(
                dataset["timestamp"].max()
            ),
            "last_target_timestamp": int(
                dataset["target_timestamp"].max()
            ),
        }

    with open(output_dir / "split_report.json", "w") as file:
        json.dump(report, file, indent=4)

    print(json.dumps(report, indent=4))
    print("\nDataset splitting completed successfully.")


if __name__ == "__main__":
    main()
