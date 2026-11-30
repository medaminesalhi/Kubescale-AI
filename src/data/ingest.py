
from pathlib import Path
import hashlib
import tarfile
import gzip
from functools import lru_cache

import pandas as pd
import yaml


COLUMNS = [
    "timestamp",
    "msname",
    "msinstanceid",
    "nodeid",
    "cpu_utilization",
    "memory_utilization",
]


@lru_cache(maxsize=None)
def select_service(service, sample_percent):
    digest = hashlib.sha256(
        service.encode("utf-8")
    ).digest()

    value = int.from_bytes(digest[:8], "big")

    return value % 100 < sample_percent


def read_chunks(stream, chunk_size):

    yield from pd.read_csv(
        stream,
        usecols=COLUMNS,
        dtype="string",
        encoding="utf-8-sig",
        chunksize=chunk_size,
    )


def read_archive(path, chunk_size):

    with tarfile.open(path, "r:gz") as archive:

        found = False

        for member in archive:

            if not member.isfile():
                continue

            if not member.name.lower().endswith(
                (".csv", ".csv.gz")
            ):
                continue

            found = True

            with archive.extractfile(member) as raw:

                if member.name.lower().endswith(".gz"):

                    with gzip.GzipFile(fileobj=raw) as stream:
                        yield from read_chunks(
                            stream, chunk_size
                        )

                else:
                    yield from read_chunks(
                        raw, chunk_size
                    )

        if not found:
            raise ValueError(f"No CSV found in {path}")


def main():

    with open("params.yaml") as file:
        config = yaml.safe_load(file)["ingestion"]

    raw_dir = Path(config["raw_dir"])
    output_dir = Path(config["output_dir"])

    output_dir.mkdir(parents=True, exist_ok=True)

    sample_percent = config["sample_percent"]
    chunk_size = config["chunk_size"]

    if not 1 <= sample_percent <= 100:
        raise ValueError("Invalid sampling percentage")

    reports = []

    for archive_id in config["archive_ids"]:

        path = raw_dir / (
            f"MSMetricsUpdate_{archive_id}.tar.gz"
        )

        print(f"Processing {path.name}", flush=True)

        parts = []
        total_rows = 0

        for chunk in read_archive(path, chunk_size):

            total_rows += len(chunk)

            chunk["msname"] = (
                chunk["msname"]
                .str.strip()
                .replace("", pd.NA)
            )

            mapping = {
                service: select_service(
                    service, sample_percent
                )
                for service in chunk["msname"].dropna().unique()
            }

            mask = chunk["msname"].map(mapping).eq(True)

            selected = chunk.loc[
                mask, COLUMNS
            ].copy()

            if not selected.empty:
                parts.append(selected)

        if not parts:
            raise ValueError(
                f"No sampled data in {path.name}"
            )

        sampled = pd.concat(parts, ignore_index=True)

        output_file = output_dir / (
            f"archive_{archive_id:02d}.parquet"
        )

        sampled.to_parquet(
            output_file,
            engine="pyarrow",
            compression="snappy",
            index=False,
        )

        reports.append({
            "archive_id": archive_id,
            "raw_rows": total_rows,
            "sampled_rows": len(sampled),
            "microservices": sampled["msname"].nunique(),
        })

        print(
            f"Raw rows: {total_rows:,} | "
            f"Selected rows: {len(sampled):,}",
            flush=True,
        )

    report = pd.DataFrame(reports)

    report.to_csv(
        output_dir / "ingestion_report.csv",
        index=False,
    )

    print("\nIngestion completed successfully.")

    print(report.to_string(index=False))

    print(
        "\nTotal sampled rows:",
        report["sampled_rows"].sum(),
    )


if __name__ == "__main__":
    main()
