<div align="center">
  <img src="docs/images/kubescale-banner.svg" alt="KubeScale AI — Predict demand. Scale proactively." width="100%" />
  <h1>KubeScale AI</h1>
  <p><strong>Predictive Kubernetes Autoscaling with Machine Learning and MLOps</strong></p>
  <p>Infrastructure as Code · Resource forecasting · Continuous delivery · Real-time observability</p>
  <p>
    <img src="https://img.shields.io/badge/Kubernetes-326CE5?style=flat-square&logo=kubernetes&logoColor=white" alt="Kubernetes" />
    <img src="https://img.shields.io/badge/Ansible-EE0000?style=flat-square&logo=ansible&logoColor=white" alt="Ansible" />
    <img src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker" />
    <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/MLflow-0194E2?style=flat-square&logo=mlflow&logoColor=white" alt="MLflow" />
    <img src="https://img.shields.io/badge/DVC-945DD6?style=flat-square&logo=dvc&logoColor=white" alt="DVC" />
    <br />
    <img src="https://img.shields.io/badge/Jenkins-D24939?style=flat-square&logo=jenkins&logoColor=white" alt="Jenkins" />
    <img src="https://img.shields.io/badge/Prometheus-E6522C?style=flat-square&logo=prometheus&logoColor=white" alt="Prometheus" />
    <img src="https://img.shields.io/badge/Grafana-F46800?style=flat-square&logo=grafana&logoColor=white" alt="Grafana" />
    <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Next.js-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js" />
    <img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript" />
  </p>
  <p><a href="#system-architecture">Architecture</a> · <a href="#predictive-autoscaling">Autoscaling</a> · <a href="#live-observability-platform">Dashboard</a> · <a href="#experimental-results">Results</a> · <a href="#getting-started">Getting started</a></p>
</div>

---

## Overview

**KubeScale AI** is a cloud-native engineering project that integrates machine learning into Kubernetes horizontal autoscaling. It combines a short-term CPU demand forecast with conventional resource-based scaling to explore how proactive capacity allocation can improve application responsiveness.

Traditional autoscaling reacts to observed resource utilization, while metric collection, scheduling and container startup introduce delays. KubeScale AI addresses this problem through an end-to-end, self-hosted laboratory connecting **Data Engineering, DevOps, Machine Learning and MLOps** — from infrastructure provisioning and telemetry collection to model serving, operational monitoring and performance evaluation.

| Capability | Implementation |
| --- | --- |
| Infrastructure automation | Multi-node Kubernetes laboratory provisioned with Vagrant and Ansible |
| Reproducible data workflows | Public trace exploration, local telemetry, temporal features and DVC |
| Model lifecycle | MLflow experiment tracking, model versioning and controlled registration |
| Automated delivery | Jenkins CI/CD, continuous training and reproducible benchmark workflows |
| Intelligent autoscaling | Five-minute CPU forecasts integrated into native Kubernetes HPA |
| Observability | Prometheus, Grafana and a dedicated Next.js live dashboard |

## Experimental results

<div align="center">
  <img src="docs/images/benchmark-performance.svg" alt="Measured mean latency, P95 and P99 reductions alongside the increase in ready Pod-minutes" width="100%" />
</div>

An automated Jenkins benchmark compared conventional reactive HPA with hybrid predictive HPA using the same staged Locust user profile. Both runs processed **1,932 requests with zero failures**.

| Metric | Reactive HPA | Hybrid HPA | Change |
| --- | ---: | ---: | ---: |
| Mean response time | 189.61 ms | **164.41 ms** | **−13.29%** |
| P95 latency | 410 ms | **330 ms** | **−19.51%** |
| P99 latency | 480 ms | **430 ms** | **−10.42%** |
| Requests | 1,932 | 1,932 | Equal |
| Throughput | 4.021 req/s | 4.022 req/s | ≈ equal |
| Error rate | 0% | 0% | Equal |
| Peak ready replicas | 7 | 7 | Equal |
| Average ready replicas | 4.689 | 6.089 | +29.86% |
| Ready Pod-minutes | 37.588 | 48.767 | +29.74% |

### Scaling behavior

<img src="docs/images/benchmark-replicas.svg" alt="Measured ready replica evolution showing six hybrid replicas available at 21.89 seconds and the reactive approach scaling later" width="100%" />

The hybrid controller first requested six replicas at **11.19 seconds**, with six ready replicas observed at **21.89 seconds**. The reactive controller's first observed upscale decision occurred at **128.97 seconds**. Hybrid provisioned capacity earlier, although reactive reached seven ready replicas first.

The Kubernetes event log provides direct evidence of forecast-triggered scaling:

```text
New size: 6; reason: external metric kubescale_predicted_cpu_cores(nil) above target
New size: 7; reason: cpu resource utilization (percentage of request) above target
```

**Interpretation:** hybrid autoscaling improved latency in this experiment at the expense of additional ready-Pod capacity. This validates the predictive control path, not universal forecasting accuracy or resource savings.

<details>
<summary><strong>Experimental methodology and limitations</strong></summary>

- Source: Jenkins `KubeScale-AI-Benchmark`, build #1, `comparison.json`, per-mode `replicas.csv` and hybrid `events.json`, recorded on December 3–4, 2026 (UTC).
- User profile: 2 → 4 → 8 → 2 concurrent Locust users, each stage lasting two minutes; both strategies started with two ready replicas.
- The experiment used one run per strategy, different pre-run idle durations and a closed-loop load generator. Equal user profiles do not guarantee equal offered request rates.
- Ready Pod-minutes measure provisioned ready capacity over time, not CPU consumption, energy or monetary cost.
- The operational model tends to overestimate CPU at idle. Its limited training campaign restricts generalization; the short recovery phase does not fully characterize scale-down.
- The forecasting service remains experimental, not production-approved. Further evaluation would be required for production use.

</details>

## System architecture

<img src="docs/images/mlops-architecture.svg" alt="Four virtual machines: MLOps server, Kubernetes control plane and two workers, operated from a Linux workstation" width="100%" />

### Infrastructure topology

| Virtual machine | Private IP | Role |
| --- | --- | --- |
| `mlops-server` | `192.168.56.10` | Jenkins controller, MLflow, PostgreSQL and SeaweedFS |
| `k8s-master` | `192.168.56.20` | Kubernetes control plane |
| `k8s-worker-01` | `192.168.56.21` | Workload and service execution |
| `k8s-worker-02` | `192.168.56.22` | Workload and service execution |

Vagrant provisions the virtual machines and Ansible configures the environment. Docker packages application components; containerd runs Kubernetes containers. A dedicated MLOps server separates experiment management and automation from the cluster. The Jenkins agent and web dashboard run on the physical Linux workstation in the demonstrated lab configuration.

The four VMs share one physical host: this is a multi-node laboratory, not a highly available production cluster.

## Predictive autoscaling

<img src="docs/images/scaling-concept.svg" alt="Runtime flow from workload metrics to Prometheus, forecast inference, external metrics adapter and a single hybrid HPA" width="100%" />

The forecasting service uses recent workload telemetry to estimate total CPU demand five minutes ahead. A forecaster computes input features, requests inference from FastAPI and exposes validated forecasts to Prometheus. Prometheus Adapter publishes the prediction through the Kubernetes External Metrics API.

The native HPA remains the sole scaling authority. It evaluates measured CPU utilization and, in hybrid mode, predicted demand. The larger valid recommendation determines the desired replica count, subject to Kubernetes stabilization, tolerance and rate limits.

| Configuration | Value |
| --- | --- |
| Forecast horizon | 5 minutes |
| Forecast refresh interval | 60 seconds |
| CPU request per workload Pod | 200 mCPU |
| Reactive CPU utilization target | 50% of request |
| Predictive target | 100 mCPU per replica (`AverageValue`) |
| Replica bounds | 2–8 |
| Scale-down stabilization | 300 seconds |

For example, a valid total CPU forecast of 570 mCPU implies a theoretical recommendation of `ceil(570 / 100) = 6` replicas. Actual HPA decisions may differ due to metric availability and controller behavior.

Forecast freshness checks prevent invalid or stale predictions from being published as valid external metrics. If the external metric becomes unavailable, the CPU signal can still support scale-up; Kubernetes may inhibit scale-down until the missing metric is available. Reactive-only mode can be restored through Ansible.

## Data engineering and machine learning

<img src="docs/images/mlops-lifecycle.svg" alt="Lifecycle from source traces and telemetry through feature engineering, evaluation, MLflow registry and Jenkins automation" width="100%" />

### Data sources

| Source | Purpose |
| --- | --- |
| [Bitbrains GWA-T-12](https://gwa.ewi.tudelft.nl/datasets/gwa-t-12-bitbrains) | Exploratory analysis of virtual-machine resource utilization |
| [Alibaba Cluster Trace Program](https://github.com/alibaba/clusterdata) | Historical cloud and microservice workload forecasting experiments |
| Prometheus + Locust | Local Kubernetes telemetry for operational CPU forecasting and load experiments |

Data workflows cover ingestion, validation, temporal alignment, aggregation, feature engineering, versioned Parquet datasets and chronological evaluation. Lagged measurements and rolling statistics preserve temporal context. DVC tracks pipeline dependencies and data artifacts, while MLflow tracks experiments and versioned models.

Historical normalized CPU traces and local Kubernetes CPU measurements are handled as distinct prediction contracts. Normalized CPU values are not treated as millicores. The operational service uses the local Kubernetes model; model selection and deployment are controlled rather than automatically promoting every training result.

## MLOps automation

Three Jenkins workflows separate software delivery, training and system evaluation.

| Pipeline | Workflow | Main outputs |
| --- | --- | --- |
| `KubeScale-AI-Pipeline` | Code validation → automated tests → optional build and deployment | Test reports, versioned prediction image, deployed inference service |
| `KubeScale-AI-CT` | DVC data → training → evaluation → registry gate | Evaluation reports and versioned candidate models |
| `KubeScale-AI-Benchmark` | Configure reactive → load test → configure hybrid → load test → restore reactive | Comparison JSON/CSV, Locust reports, replica samples and events |

```mermaid
flowchart LR
    Git[Git repository] --> CI[Jenkins CI/CD]
    CI --> Tests[Tests and coverage]
    Tests --> Image[Prediction image]
    Image --> Ansible[Ansible delivery]
    Ansible --> K8s[Kubernetes]
    DVC[DVC datasets] --> CT[Jenkins CT]
    CT --> Gate[Evaluation gate]
    Gate --> Registry[MLflow registry]
    Registry --> K8s
    K8s --> Bench[Jenkins Benchmark]
    Bench --> Reports[Archived reports]
```

PostgreSQL persists MLflow metadata, and SeaweedFS provides S3-compatible artifact storage. Model aliases separate reviewed historical experiments from experimental operational serving. Model registration does not imply automatic production promotion.

## Live observability platform

<img src="docs/images/platform-live.png" alt="Actual KubeScale AI dashboard running in LIVE mode with measured CPU, forecast, six ready replicas and connected services" width="100%" />

*Actual local dashboard capture during live operation. The visible forecast overestimation reflects the experimental model's behavior; the chart is not a benchmark replay.*

The read-only Next.js platform consolidates runtime telemetry, model metadata, automation history and experimental results in a single interface. Server-side integrations connect to Prometheus, Kubernetes, MLflow, Jenkins and the prediction API. Forecasts are plotted against their future target timestamps rather than their scrape timestamps.

| Page | Responsibility |
| --- | --- |
| Overview | Current CPU, forecast, replicas, request rate and source health |
| Infrastructure | VM topology, Kubernetes nodes, Pods and resources |
| Live Autoscaling | Forecast history, replica recommendations, HPA state and events |
| Model Registry | Model versions, aliases and recorded evaluation metrics |
| MLOps Pipelines | Jenkins build history and pipeline status |
| Benchmarks | Archived comparative metrics and measured replica evolution |
| Architecture | Infrastructure and component relationships |

The dashboard offers light and dark themes, periodic refresh and explicit demo/live modes. Live mode reports unavailable sources instead of silently substituting synthetic data. Grafana complements the application with infrastructure and application monitoring.

## Technology stack

| Domain | Technologies |
| --- | --- |
| Infrastructure as Code | Vagrant, Ansible |
| Container orchestration | Docker, containerd, Kubernetes, Helm, Flannel |
| Data engineering | Python, pandas, Jupyter, Parquet, DVC |
| Machine learning | scikit-learn, temporal forecasting, MLflow |
| Model serving | FastAPI, Prometheus client |
| Metadata and storage | PostgreSQL, SeaweedFS |
| Observability | Prometheus, Grafana, Metrics Server, Prometheus Adapter |
| Automation and testing | Jenkins, pytest, Locust |
| Web platform | Next.js, React, TypeScript, Tailwind CSS, Recharts |

## Repository organization

```text
kubescale-ai/
├── apps/                         # Instrumented workload and prediction service
├── infrastructure/
│   ├── vagrant/                  # Virtual machine topology
│   ├── ansible/                  # Inventories, playbooks and service roles
│   └── kubernetes/               # Kubernetes manifests and monitoring assets
├── notebooks/                    # Exploratory data analysis
├── src/                          # Data collection, training, registry, monitoring
├── configs/                      # Project configuration
├── data/                         # DVC-managed datasets
├── models/                       # Model artifacts
├── requirements/                 # Python dependency groups
├── jenkins/                      # CT and benchmark pipelines
├── tests/                        # Automated tests and load scenarios
├── platform/                     # Next.js observability application
├── docs/images/                  # Architecture and benchmark visuals
├── dvc.yaml                      # Data and training pipeline
├── Jenkinsfile                   # Prediction CI/CD
└── README.md
```

The tree is a high-level map; generated data, local configuration and artifacts are not necessarily tracked in Git.

## Getting started

### Prerequisites

- Linux workstation with sufficient CPU, RAM and disk for four VMs.
- Git, Vagrant, VirtualBox, Ansible and Python 3 with virtual environments.
- Access to dataset providers and configured DVC storage for reproducible training.
- Node.js 22 and npm for the web platform.

### 1. Provision the laboratory

```bash
git clone https://github.com/medaminesalhi/Kubescale-AI.git kubescale-ai
cd kubescale-ai/infrastructure/vagrant
vagrant up
vagrant status
```

From `infrastructure/ansible`, configure the environment using the lab inventory and the supplied playbooks. The infrastructure bootstrap sequence includes `bootstrap.yml`, `mlops.yml`, `kubernetes.yml`, `k8s_addons.yml`, `monitoring.yml` and `workload.yml`. Review inventory, service credentials and role prerequisites before provisioning. Model serving additionally requires a registered compatible model and the prediction deployment playbook.

### 2. Inspect the cluster

From `infrastructure/vagrant`:

```bash
vagrant ssh k8s-master -c 'kubectl get nodes -o wide'
vagrant ssh k8s-master -c 'kubectl get pods -A'
vagrant ssh k8s-master -c 'kubectl get hpa -n workloads'
curl -fsS http://192.168.56.21:30080/health
```

### 3. Reproduce the data workflows

Create the appropriate Python environment, install the dependency group for the desired pipeline and configure the DVC remote. Obtain original datasets under their provider terms; do not commit large traces or restricted derived artifacts into Git.

```bash
dvc dag
dvc pull
dvc repro
```

Select the relevant DVC stages when only a particular experiment is required. Access to the original lab's local DVC storage and MLflow artifacts is environment-specific.

### 4. Launch the web platform

From the repository root:

```bash
cd platform
cp -n .env.example .env.local
npm install
npm test
npm run typecheck
npm run dev -- --hostname 127.0.0.1 --port 3001
```

Open [http://localhost:3001](http://localhost:3001). Follow the [platform configuration guide](platform/README.md) to activate `PLATFORM_MODE=live`, connect the service endpoints and configure read-only credentials. Keep the dashboard local to the trusted lab; it does not implement its own authentication layer.

### 5. Explore autoscaling and benchmarking

From `infrastructure/ansible`, with the prediction service and external metric available:

```bash
ansible-playbook -i inventories/lab/hosts.yml playbooks/autoscaling.yml -e autoscaling_mode=hybrid
```

Use the Jenkins benchmark job to run the automated reactive/hybrid comparison, or run the independent Locust demonstration scenario for live observation. Avoid simultaneous benchmark and demonstration traffic. After the demonstration, restore reactive-only scaling:

```bash
ansible-playbook -i inventories/lab/hosts.yml playbooks/autoscaling.yml -e autoscaling_mode=reactive
```

### Service access

| Interface | Lab address |
| --- | --- |
| KubeScale AI Platform | `http://127.0.0.1:3001` |
| Jenkins | `http://192.168.56.10:8080` |
| MLflow | `http://192.168.56.10:5000` |
| Workload | `http://192.168.56.21:30080` |
| Prometheus | `http://127.0.0.1:9090` (local tunnel) |
| Grafana | `http://127.0.0.1:3000` (local tunnel) |
| Prediction API | `http://127.0.0.1:8003` (local tunnel) |

The addresses are specific to the private laboratory. See the platform guide for tunnel setup. Do not expose internal services or administrative proxies publicly, disable TLS verification, or commit tokens and `.env.local` files.

## Engineering principles

- Infrastructure as Code and configuration-driven delivery.
- Versioned data, model artifacts and reproducible experiments.
- Separation of training, inference, scaling and presentation responsibilities.
- Consistent offline and online feature definitions and explicit resource units.
- Bounded scaling and explicit experimental model governance.
- Evidence-based evaluation of performance and resource trade-offs.

## References

[Kubernetes HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) · [Prometheus](https://prometheus.io/docs/) · [MLflow](https://mlflow.org/docs/latest/) · [DVC](https://dvc.org/doc) · [Ansible](https://docs.ansible.com/) · [Jenkins](https://www.jenkins.io/doc/) · [Locust](https://docs.locust.io/) · [Next.js](https://nextjs.org/docs)

## Author

**Mohamed Amine Salhi** — Data Engineering · DevOps · MLOps

[GitHub](https://github.com/medaminesalhi)

---

<p align="center"><strong>KubeScale AI</strong> · Observe → Learn → Predict → Scale</p>
