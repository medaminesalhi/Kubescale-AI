<div align="center">
  <img src="docs/images/kubescale-banner.svg" alt="KubeScale AI — Predict demand. Scale proactively." width="100%" />
  <h1>KubeScale AI</h1>
  <p><strong>Predictive Kubernetes Autoscaling with Machine Learning and MLOps</strong></p>
  <p>Cloud-native infrastructure · Time-series forecasting · Intelligent resource management</p>
  <p>
    <img src="https://img.shields.io/badge/Kubernetes-326CE5?logo=kubernetes&logoColor=white" alt="Kubernetes" />
    <img src="https://img.shields.io/badge/Ansible-EE0000?logo=ansible&logoColor=white" alt="Ansible" />
    <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white" alt="Prometheus" />
    <img src="https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white" alt="Grafana" />
    <img src="https://img.shields.io/badge/MLflow-0194E2?logo=mlflow&logoColor=white" alt="MLflow" />
    <img src="https://img.shields.io/badge/DVC-945DD6?logo=dvc&logoColor=white" alt="DVC" />
    <img src="https://img.shields.io/badge/Jenkins-D24939?logo=jenkins&logoColor=white" alt="Jenkins" />
  </p>
</div>

## Overview

**KubeScale AI** is an end-to-end engineering project designed to anticipate Kubernetes workload demand through machine learning and automate resource allocation before application saturation occurs.

Traditional reactive autoscaling responds to observed resource utilization. Metric collection, scheduling and container startup can introduce delays during sudden workload increases. KubeScale AI explores a proactive approach that combines historical workload analysis, time-series forecasting and controlled Kubernetes scaling decisions.

The project unifies **Data Engineering, DevOps, Machine Learning and MLOps** in a self-hosted, reproducible cloud-native laboratory. Its design covers the entire lifecycle, from infrastructure provisioning and telemetry collection to model delivery, scaling and continuous evaluation.

## Objectives

- Automate the provisioning and configuration of a multi-node Kubernetes environment.
- Collect and analyze application and infrastructure metrics under realistic workload variations.
- Build reproducible data pipelines using public workload traces and local telemetry.
- Forecast future resource demand to support proactive scaling decisions.
- Manage the machine learning lifecycle through versioning, experiment tracking and automation.
- Evaluate predictive autoscaling against traditional Kubernetes HPA using reliability, performance and resource-efficiency metrics.

## System architecture

The following diagrams describe the project's end-to-end system design.

<img src="docs/images/mlops-architecture.svg" alt="End-to-end architecture connecting telemetry, data pipelines, model management, inference and Kubernetes scaling" width="100%" />

### Infrastructure and observability

```mermaid
flowchart LR
    Dev[Developer workstation] -->|Vagrant and Ansible| CP[Kubernetes control plane]
    Dev --> MLOps[MLOps services]
    CP --> W1[Worker node 1]
    CP --> W2[Worker node 2]
    L[Locust] --> S[Workload Service]
    S --> P1[Application Pod]
    S --> P2[Application Pod]
    W1 --- P1
    W2 --- P2
    P1 -->|Metrics| Prom[Prometheus]
    P2 -->|Metrics| Prom
    Prom --> G[Grafana]
    Prom --> MLOps
    MS[Metrics Server] --> CP
```

The infrastructure separates cluster management, application execution, telemetry and MLOps services. Ansible manages configuration, Kubernetes orchestrates containerized workloads, and Prometheus and Grafana support system observability. Locust generates controlled HTTP traffic for reproducible performance experiments.

### Data and machine learning lifecycle

```mermaid
flowchart TD
    A[Alibaba and Bitbrains traces] --> C[Data ingestion and validation]
    B[Historical Prometheus metrics] --> C
    C --> D[Preprocessing and aggregation]
    D --> E[Time-series feature engineering]
    E --> F[Training and temporal evaluation]
    F --> G[MLflow tracking and model registry]
    G --> H[Forecast inference service]
    B --> H
    H --> I[Predictive scaling policy]
    I --> J[Kubernetes workloads]
    J --> B
    H --> K[Model monitoring]
    K -->|Reviewed retraining| F
    L[DVC] -.-> D
    M[Jenkins] -.-> F
```

## Technology stack

| Domain | Technologies | Responsibility |
| --- | --- | --- |
| Infrastructure | Vagrant, Ansible | Virtual machine provisioning and configuration automation |
| Containers and orchestration | Docker, containerd, Kubernetes | Container packaging, scheduling and replica management |
| Application | Python | Instrumented HTTP workload and forecasting components |
| Observability | Prometheus, Grafana, Metrics Server | Metric collection, visualization and resource monitoring |
| Performance testing | Locust | Controlled workload generation and load testing |
| Data engineering | Python, pandas, Jupyter, Parquet | Exploration, validation and feature pipelines |
| Machine learning | Time-series forecasting, supervised learning | Resource demand prediction and evaluation |
| Data versioning | DVC | Reproducible data and training workflows |
| Model lifecycle | MLflow | Experiment tracking, artifact management and model registry |
| Metadata and artifacts | PostgreSQL, SeaweedFS | Metadata persistence and object storage |
| CI/CD | Jenkins | Workflow automation, validation and delivery |
| Autoscaling | Kubernetes HPA, predictive scaling policy | Reactive baseline and forecast-driven capacity management |

## Infrastructure and workload

The laboratory uses a Kubernetes control plane, two worker nodes and an MLOps service environment. Virtual machines are provisioned with Vagrant and configured using Ansible to provide a repeatable test environment.

The instrumented workload exposes HTTP endpoints for application health, CPU-intensive computation and Prometheus metrics.

| Endpoint | Purpose |
| --- | --- |
| `/` | Application response |
| `/health` | Health check |
| `/compute` | CPU-intensive workload generation |
| `/metrics` | Prometheus-compatible metrics |

The Kubernetes workload is exposed through a Service in the `workloads` namespace. Its NodePort configuration provides a reachable endpoint for the load generator.

## Data engineering

### Data sources

| Dataset | Description |
| --- | --- |
| [Bitbrains GWA-T-12](https://gwa.ewi.tudelft.nl/datasets/gwa-t-12-bitbrains) | Historical virtual machine resource utilization traces |
| [Alibaba Cluster Trace Program](https://github.com/alibaba/clusterdata) | Large-scale cloud infrastructure and microservice workload traces |
| Prometheus and Locust | Local Kubernetes telemetry collected during controlled workload experiments |

### Data pipeline

```mermaid
flowchart LR
    A[Raw traces and telemetry] --> B[Validation and cleaning]
    B --> C[Time alignment and aggregation]
    C --> D[Feature engineering]
    D --> E[Versioned Parquet datasets]
    E --> F[Chronological dataset partitions]
```

The pipeline focuses on data quality, consistent resource units, entity-level time-series processing and reproducibility. Historical observations, lagged measurements and rolling statistics provide the information required for forecasting. Chronological evaluation and leakage prevention preserve the temporal integrity of the data.

Public workload traces provide a foundation for experimentation; representative Kubernetes telemetry is essential for validating the applicability of forecasting to the local workload.

## Machine learning and MLOps

The forecasting component estimates future CPU demand from historical measurements, using a short-term prediction horizon suitable for Kubernetes scaling decisions. The design is independent of any specific learning algorithm and supports model evaluation, selection and replacement.

The MLOps architecture organizes the model lifecycle around:

- **DVC:** reproducible datasets and data-processing dependencies.
- **MLflow:** experiment tracking, model artifacts, versioning and registry management.
- **PostgreSQL and SeaweedFS:** metadata and artifact storage.
- **Jenkins:** automated testing, training and delivery workflows.
- **Inference and monitoring:** consistent feature computation, model serving, prediction quality, drift detection and controlled retraining.

Model promotion is governed by validation criteria, and the architecture supports rollback to a previously accepted model.

## Predictive autoscaling

<img src="docs/images/scaling-concept.svg" alt="Illustrative comparison of reactive and predictive resource allocation" width="100%" />

*Conceptual illustration, not a measured performance result.*

| Reactive autoscaling | Predictive autoscaling |
| --- | --- |
| Responds to observed demand | Uses forecast demand to anticipate capacity needs |
| Scales based on measured metrics | Supports proactive replica recommendations |
| Serves as the comparison baseline | Aims to reduce the impact of scaling delays |

The predictive policy translates forecasts into bounded replica recommendations, respecting resource units, minimum and maximum replicas, stabilization windows and scaling-rate limits. When predictions are stale or unreliable, a safe reactive fallback is required. A single scaling authority prevents competing controllers from modifying replica counts independently.

## Observability and evaluation

Prometheus and Grafana provide the telemetry required to understand workload behavior, resource pressure and application performance. Locust enables repeatable tests with stable traffic, gradual ramps and sudden demand spikes.

The evaluation framework compares fixed-capacity, reactive and predictive scaling strategies under equivalent workloads.

| Evaluation dimension | Indicators |
| --- | --- |
| Application performance | Throughput, p95/p99 latency and error rate |
| Resource efficiency | CPU and memory utilization, replica-minutes and idle capacity |
| Scaling behavior | Time to readiness, replica changes and scaling stability |
| Forecast quality | Prediction error, peak-demand accuracy and inference latency |
| Operational reliability | Availability, fallback behavior and reproducibility |

The objective is to measure the balance between application responsiveness, resource consumption and operational stability, rather than assume a performance improvement.

## Repository organization

The repository is organized around infrastructure, application workloads, data pipelines, machine learning artifacts and documentation. The following is a high-level directory map; consult the checkout for exact module and playbook paths.

```text
kubescale-ai/
├── apps/                # Application and service components
├── infrastructure/      # Vagrant and Kubernetes configuration
├── notebooks/           # Exploratory data analysis
├── configs/             # Pipeline and application configuration
├── data/                # Raw, processed and feature datasets
├── models/              # Model artifacts
├── tests/               # Validation and load testing
├── docs/                # Architecture and documentation assets
├── dvc.yaml             # Reproducible data and ML pipeline
└── README.md
```

## Getting started

### Prerequisites

- Linux workstation with sufficient CPU, memory and disk space for the virtual machines.
- Git, Vagrant, a compatible virtualization provider and Ansible.
- Python 3 and a virtual environment.
- Kubernetes CLI (`kubectl`) and access to the lab cluster.
- DVC and the relevant Python dependencies for the data pipeline.

### Clone the repository

```bash
git clone https://github.com/medaminesalhi/Kubescale-AI.git kubescale-ai
cd kubescale-ai
```

### Start the infrastructure

```bash
cd infrastructure/vagrant
vagrant up
vagrant status
cd ../..
```

Use the repository's Ansible inventory and playbooks to configure the nodes and deploy services. Environment-specific inventory paths and service settings depend on the lab configuration.

### Inspect Kubernetes and the workload

With the cluster's kubeconfig available:

```bash
kubectl get nodes -o wide
kubectl get pods -A
kubectl get all -n workloads
kubectl top nodes
kubectl top pods -n workloads
```

Test the application by substituting a reachable worker node address:

```bash
curl http://NODE_IP:30080/health
curl http://NODE_IP:30080/compute
curl http://NODE_IP:30080/metrics
```

### Reproduce the data pipeline

Install the project's Python dependencies, configure the dataset paths and obtain the original traces from their providers. From the repository root, use DVC to inspect and reproduce the configured pipeline:

```bash
dvc dag
dvc repro
```

Keep large raw datasets, local virtual machine files, secrets and generated artifacts outside ordinary Git history. Use the configured DVC storage for versioned data artifacts.

## Engineering principles

- Infrastructure as Code and configuration-driven workflows.
- Reproducible experiments and versioned data and models.
- Separation of infrastructure, data processing, model serving and scaling responsibilities.
- Consistent offline and online feature definitions.
- Safe scaling boundaries and model rollback mechanisms.
- Evidence-based evaluation using representative workloads.

## References

- [Kubernetes documentation](https://kubernetes.io/docs/) and [Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [Vagrant](https://developer.hashicorp.com/vagrant/docs) and [Ansible](https://docs.ansible.com/)
- [Prometheus](https://prometheus.io/docs/) and [Grafana](https://grafana.com/docs/)
- [Locust](https://docs.locust.io/)
- [DVC](https://dvc.org/doc) and [MLflow](https://mlflow.org/docs/latest/)
- [Jenkins](https://www.jenkins.io/doc/), [PostgreSQL](https://www.postgresql.org/docs/) and [SeaweedFS](https://github.com/seaweedfs/seaweedfs)

## Author

**Mohamed Amine Salhi** — Data Engineering, Cloud-Native Infrastructure, DevOps and MLOps.

[GitHub](https://github.com/medaminesalhi)

---

<p align="center"><strong>KubeScale AI</strong> · Observe → Learn → Predict → Scale</p>
