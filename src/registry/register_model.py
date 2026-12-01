import json

import mlflow
from mlflow import MlflowClient


def main():

    mlflow.set_tracking_uri(
        "http://192.168.56.10:5000"
    )

    client = MlflowClient()

    model_name = "kubescale-alibaba-cpu-forecaster"

    # Load optimization results.

    with open(
        "reports/alibaba/tuned_random_forest.json"
    ) as f:
        tuning = json.load(f)

    # Load final test results.

    with open(
        "reports/alibaba/final_test.json"
    ) as f:
        test = json.load(f)

    improvement = test["score_improvement_percent"]

    # Quality gate.

    if improvement is None or improvement <= 0:
        raise ValueError(
            "Model does not outperform Persistence"
        )

    model_uri = tuning["mlflow_model_uri"]
    run_id = tuning["mlflow_run_id"]

    # Register the final test results in MLflow.

    metrics = test["tuned_random_forest"]

    for key, value in metrics.items():

        client.log_metric(
            run_id,
            f"test_{key}",
            float(value),
        )

    client.log_metric(
        run_id,
        "test_score_improvement_percent",
        improvement,
    )

    client.log_artifact(
        run_id,
        "reports/alibaba/final_test.json",
    )

    # Register the existing trained model.

    version = mlflow.register_model(
        model_uri=model_uri,
        name=model_name,
    )

    # Add model governance information.

    tags = {
        "algorithm": "random_forest",
        "dataset": "alibaba_microservices_2022",
        "validation_status": "passed",
        "deployment_scope": "experimental",
        "production_ready": "false",
        "horizon_minutes": "5",
        "test_score_improvement_percent": str(improvement),
    }

    for key, value in tags.items():

        client.set_model_version_tag(
            model_name,
            version.version,
            key,
            value,
        )

    # Assign champion alias.

    registered = client.get_registered_model(
        model_name
    )

    alias = (
        "challenger"
        if "champion" in registered.aliases
        else "champion"
    )

    client.set_registered_model_alias(
        model_name,
        alias,
        version.version,
    )

    print("\nModel registered successfully")
    print("Name:", model_name)
    print("Version:", version.version)
    print("Alias:", alias)
    print("Test improvement:", improvement)
    print("URI:", f"models:/{model_name}@{alias}")


if __name__ == "__main__":
    main()