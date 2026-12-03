
import csv
import json
import os
import subprocess
import sys
import time

from pathlib import Path
from urllib.request import urlopen


# ==========================================
# Project configuration
# ==========================================

ROOT = Path(__file__).resolve().parents[2]

ANSIBLE_DIR = ROOT / "infrastructure/ansible"

OUTPUT = Path(
    os.environ.get(
        "BENCHMARK_DIR",
        "reports/benchmark/local",
    )
).resolve()

HOST = "http://192.168.56.21:30080"

MASTER = "vagrant@192.168.56.20"

SSH_KEY = Path.home() / ".ssh/id_ed25519"

NAMESPACE = "workloads"

DEPLOYMENT = "kubescale-workload"


# ==========================================
# Benchmark configuration
# ==========================================

MODES = ["reactive", "hybrid"]

IDLE_SECONDS = 300

HYBRID_IDLE_SECONDS = 660

SAMPLE_INTERVAL = 10

MIN_BENCHMARK_DURATION = 460


# ==========================================
# Kubernetes communication
# ==========================================

def kubectl(*args):

    result = subprocess.run(
        [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=5",
            "-i", str(SSH_KEY),
            MASTER,
            "kubectl",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )

    return result.stdout


# ==========================================
# Configure autoscaling mode with Ansible
# ==========================================

def configure_mode(mode):

    if mode not in ["static", "reactive", "hybrid"]:
        raise ValueError(f"Unsupported mode: {mode}")

    variables = {
        "autoscaling_mode": (
            "hybrid"
            if mode == "hybrid"
            else "reactive"
        ),

        "autoscaling_min_replicas": 2,

        "autoscaling_max_replicas": (
            2 if mode == "static" else 8
        ),
    }

    print(
        f"Configuring autoscaling mode: {mode}",
        flush=True,
    )

    subprocess.run(
        [
            "ansible-playbook",
            "-i", "inventories/lab/hosts.yml",
            "playbooks/autoscaling.yml",
            "-e", json.dumps(variables),
            "-e",
            f"ansible_ssh_private_key_file={SSH_KEY}",
        ],
        cwd=ANSIBLE_DIR,
        check=True,
        timeout=300,
    )


# ==========================================
# Retrieve Deployment status
# ==========================================

def deployment_status():

    deployment = json.loads(
        kubectl(
            "get",
            "deployment",
            DEPLOYMENT,
            "-n",
            NAMESPACE,
            "-o",
            "json",
        )
    )

    return {
        "desired": deployment["spec"]["replicas"],

        "ready": deployment["status"].get(
            "readyReplicas", 0
        ),
    }


# ==========================================
# Retrieve workload HPA
# ==========================================

def workload_hpa():

    resources = json.loads(
        kubectl(
            "get",
            "hpa",
            "-n",
            NAMESPACE,
            "-o",
            "json",
        )
    )

    matches = [
        item
        for item in resources["items"]
        if (
            item["spec"]["scaleTargetRef"]["name"]
            == DEPLOYMENT
            and
            item["spec"]["scaleTargetRef"]["kind"]
            == "Deployment"
        )
    ]

    if len(matches) != 1:

        raise RuntimeError(
            "Expected exactly one workload HPA"
        )

    return matches[0]


# ==========================================
# Verify autoscaling configuration
# ==========================================

def verify_mode(mode):

    spec = workload_hpa()["spec"]

    expected_max = (
        2 if mode == "static" else 8
    )

    if spec["minReplicas"] != 2:

        raise RuntimeError(
            "Incorrect minimum replicas"
        )

    if spec["maxReplicas"] != expected_max:

        raise RuntimeError(
            "Incorrect maximum replicas"
        )

    types = {
        metric["type"]
        for metric in spec["metrics"]
    }

    expected_types = (
        {"Resource", "External"}
        if mode == "hybrid"
        else {"Resource"}
    )

    if types != expected_types:

        raise RuntimeError(
            f"Incorrect HPA mode: {types}"
        )

    print(
        f"Autoscaling mode verified: {mode}",
        flush=True,
    )


# ==========================================
# Wait for initial replicas
# ==========================================

def wait_for_two_replicas():

    deadline = time.monotonic() + 180

    while time.monotonic() < deadline:

        status = deployment_status()

        if (
            status["desired"] == 2
            and status["ready"] == 2
        ):

            return

        print(
            f"Waiting for 2 replicas: {status}",
            flush=True,
        )

        time.sleep(5)

    raise RuntimeError(
        "Two ready replicas not available"
    )


# ==========================================
# Reset workload before each benchmark
# ==========================================

def reset_workload(mode):

    # Temporarily fix the workload at 2 replicas.

    configure_mode("static")

    verify_mode("static")

    wait_for_two_replicas()

    idle_seconds = (
        HYBRID_IDLE_SECONDS
        if mode == "hybrid"
        else IDLE_SECONDS
    )

    idle_minutes = idle_seconds // 60

    print(
        "Workload reset: 2 ready replicas",
        flush=True,
    )

    print(
        f"Idle period: {idle_minutes} minutes",
        flush=True,
    )

    for minute in range(idle_minutes):

        time.sleep(60)

        print(
            f"Idle: {minute + 1}/{idle_minutes} minutes",
            flush=True,
        )

    wait_for_two_replicas()


# ==========================================
# Collect Kubernetes observations
# ==========================================

def sample_status(start):

    deployment = deployment_status()

    hpa = workload_hpa()

    status = hpa.get("status", {})

    external_value = ""

    for metric in status.get(
        "currentMetrics", []
    ):

        if metric["type"] == "External":

            external_value = (
                metric["external"]["current"]
                .get("averageValue", "")
            )

    return {
        "timestamp": time.time(),

        "elapsed_seconds": round(
            time.monotonic() - start, 2
        ),

        "desired_replicas": deployment["desired"],

        "ready_replicas": deployment["ready"],

        "hpa_desired_replicas": status.get(
            "desiredReplicas", ""
        ),

        "external_average_cpu": external_value,
    }


# ==========================================
# Calculate benchmark results
# ==========================================

def collect_summary(mode, directory, samples):

    stats_path = directory / "load_stats.csv"

    with stats_path.open(
        encoding="utf-8"
    ) as file:

        rows = list(
            csv.DictReader(file)
        )

    aggregate = next(
        row
        for row in rows
        if row["Name"] == "Aggregated"
    )

    requests = int(
        aggregate["Request Count"]
    )

    failures = int(
        aggregate["Failure Count"]
    )

    if requests == 0 or len(samples) < 2:

        raise RuntimeError(
            "Insufficient benchmark observations"
        )

    # Estimate ready Pod-minutes.

    pod_minutes = sum(
        a["ready_replicas"]
        * (
            b["elapsed_seconds"]
            - a["elapsed_seconds"]
        )
        / 60
        for a, b in zip(
            samples,
            samples[1:],
        )
    )

    duration_minutes = (
        samples[-1]["elapsed_seconds"]
        - samples[0]["elapsed_seconds"]
    ) / 60

    if duration_minutes <= 0:

        raise RuntimeError(
            "Invalid benchmark duration"
        )

    return {
        "mode": mode,

        "requests": requests,

        "failures": failures,

        "error_rate_percent": round(
            100 * failures / requests,
            3,
        ),

        "average_latency_ms": round(
            float(
                aggregate["Average Response Time"]
            ),
            2,
        ),

        "p95_ms": float(
            aggregate["95%"]
        ),

        "p99_ms": float(
            aggregate["99%"]
        ),

        "requests_per_second": round(
            float(aggregate["Requests/s"]),
            3,
        ),

        "initial_replicas": samples[0][
            "ready_replicas"
        ],

        "max_ready_replicas": max(
            row["ready_replicas"]
            for row in samples
        ),

        "average_ready_replicas": round(
            pod_minutes / duration_minutes,
            3,
        ),

        "ready_pod_minutes": round(
            pod_minutes,
            3,
        ),

        "observed_duration_seconds": round(
            duration_minutes * 60,
            2,
        ),

        "replica_samples": len(samples),

        "external_metric_samples": sum(
            bool(row["external_average_cpu"])
            for row in samples
        ),
    }


# ==========================================
# Execute one benchmark strategy
# ==========================================

def benchmark(mode):

    directory = OUTPUT / mode

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(
        f"\n===== {mode.upper()} =====",
        flush=True,
    )

    # Reset the workload.

    reset_workload(mode)

    # Activate the selected strategy.

    configure_mode(mode)

    verify_mode(mode)

    before = workload_hpa()

    (directory / "hpa_before.json").write_text(
        json.dumps(before, indent=2)
    )

    # Locust command.

    command = [
        sys.executable,
        "-m",
        "locust",

        "-f",
        str(
            ROOT / "tests/load/benchmark_locust.py"
        ),

        "--headless",

        "--host",
        HOST,

        "--csv",
        str(directory / "load"),

        "--csv-full-history",

        "--html",
        str(directory / "report.html"),

        "--only-summary",

        "--stop-timeout",
        "10",

        "--exit-code-on-error",
        "0",
    ]

    samples = []

    start = time.monotonic()

    print(
        "Starting Locust benchmark",
        flush=True,
    )

    process = subprocess.Popen(
        command,
        cwd=ROOT,
    )

    try:

        with (directory / "replicas.csv").open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "timestamp",
                    "elapsed_seconds",
                    "desired_replicas",
                    "ready_replicas",
                    "hpa_desired_replicas",
                    "external_average_cpu",
                ],
            )

            writer.writeheader()

            while True:

                sample = sample_status(start)

                samples.append(sample)

                writer.writerow(sample)

                file.flush()

                print(
                    json.dumps(sample),
                    flush=True,
                )

                if process.poll() is not None:
                    break

                try:

                    process.wait(
                        timeout=SAMPLE_INTERVAL
                    )

                except subprocess.TimeoutExpired:
                    pass

        if process.returncode != 0:

            raise RuntimeError(
                "Locust execution failed"
            )

        if (
            time.monotonic() - start
            < MIN_BENCHMARK_DURATION
        ):

            raise RuntimeError(
                "Load test ended too early"
            )

    finally:

        if process.poll() is None:

            process.terminate()

            try:

                process.wait(timeout=20)

            except subprocess.TimeoutExpired:

                process.kill()

                process.wait()

    # Save Kubernetes configuration and events.

    (directory / "hpa_after.json").write_text(
        json.dumps(
            workload_hpa(),
            indent=2,
        )
    )

    (directory / "events.json").write_text(
        kubectl(
            "get",
            "events",
            "-n",
            NAMESPACE,
            "-o",
            "json",
        )
    )

    # Generate summary.

    summary = collect_summary(
        mode,
        directory,
        samples,
    )

    (directory / "summary.json").write_text(
        json.dumps(
            summary,
            indent=2,
        )
    )

    print(
        json.dumps(summary, indent=2),
        flush=True,
    )

    if (
        mode == "hybrid"
        and summary["external_metric_samples"] == 0
    ):

        raise RuntimeError(
            "No external metric observed during hybrid benchmark"
        )

    return summary


# ==========================================
# Save comparative report
# ==========================================

def save_comparison(results):

    (OUTPUT / "comparison.json").write_text(
        json.dumps(
            results,
            indent=2,
        )
    )

    with (OUTPUT / "comparison.csv").open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(results[0]),
        )

        writer.writeheader()

        writer.writerows(results)


# ==========================================
# Main benchmark pipeline
# ==========================================

def main():

    OUTPUT.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(
        "Validating workload availability",
        flush=True,
    )

    with urlopen(
        f"{HOST}/health",
        timeout=10,
    ) as response:

        if response.status != 200:

            raise RuntimeError(
                "Workload unavailable"
            )

    print(
        "Validating external predictive metric",
        flush=True,
    )

    metric = json.loads(
        kubectl(
            "get",
            "--raw",
            "/apis/external.metrics.k8s.io/"
            "v1beta1/namespaces/workloads/"
            "kubescale_predicted_cpu_cores",
        )
    )

    if len(metric.get("items", [])) != 1:

        raise RuntimeError(
            "External metric unavailable"
        )

    print(
        "External metric:",
        metric["items"][0]["value"],
        flush=True,
    )

    # Inform Jenkins that cluster state may change.
    # Jenkins post actions restore reactive mode.

    (OUTPUT / "started").touch()

    results = []

    for mode in MODES:

        result = benchmark(mode)

        results.append(result)

        save_comparison(results)

    print(
        "\n===== FINAL RESULTS =====",
        flush=True,
    )

    print(
        json.dumps(
            results,
            indent=2,
        ),
        flush=True,
    )

    print(
        f"Reports saved in: {OUTPUT}",
        flush=True,
    )


if __name__ == "__main__":

    main()
