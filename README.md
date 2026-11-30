<div align="center">
  <img src="docs/images/kubescale-banner.svg" alt="KubeScale AI — predictive Kubernetes autoscaling" width="100%" />
  <h1>KubeScale AI</h1>
  <p><strong>Predictive Kubernetes Autoscaling with Machine Learning and MLOps</strong></p>
  <p>A self-hosted engineering lab for forecasting resource demand and evaluating proactive scaling strategies against reactive Kubernetes autoscaling.</p>
  <p>
    <img src="https://img.shields.io/badge/Kubernetes-326CE5?logo=kubernetes&logoColor=white" alt="Kubernetes" />
    <img src="https://img.shields.io/badge/Ansible-EE0000?logo=ansible&logoColor=white" alt="Ansible" />
    <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white" alt="Prometheus" />
    <img src="https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white" alt="Grafana" />
    <img src="https://img.shields.io/badge/MLOps-in%20development-64748b" alt="MLOps in development" />
  </p>
</div>

> **Project status:** Active development. The Kubernetes lab, observability stack, workload deployment and initial load tests are operational. Dataset exploration is underway; the predictive model, automated model lifecycle and predictive scaling controller are target capabilities, not completed results.

## Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Infrastructure and workload](#infrastructure-and-workload)
- [Data engineering](#data-engineering)
- [Machine learning and MLOps](#machine-learning-and-mlops)
- [Autoscaling strategy](#autoscaling-strategy)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Observability and experiments](#observability-and-experiments)
- [Evaluation and safety](#evaluation-and-safety)
- [Roadmap](#roadmap)
- [Limitations](#limitations)
- [Author](#author)

## Overview

Cloud-native workloads experience changes in resource demand over time. Kubernetes Horizontal Pod Autoscaler (HPA) typically reacts to observed metrics, which means that metric collection, scaling decisions, scheduling and application startup can introduce a delay before extra capacity becomes available. During sudden traffic increases, this delay may lead to higher latency or resource pressure.

**KubeScale AI** investigates whether machine learning can anticipate resource demand approximately **five minutes ahead**, enabling the system to provision capacity before a predicted increase in traffic. The project brings together infrastructure automation, Kubernetes, observability, time-series data engineering, machine learning and MLOps in a single reproducible lab.

### Objectives

- Provision a repeatable multi-node Kubernetes environment using Vagrant and Ansible.
- Deploy an instrumented application and generate controlled traffic using Locust.
- Collect CPU, memory and application metrics and build a time-series dataset.
- Explore real-world infrastructure traces and their suitability for forecasting.
- Train and evaluate forecasting models with temporal validation.
- Implement a bounded predictive scaling policy and compare it with reactive HPA.
- Establish a reproducible model lifecycle with experiment tracking, data versioning, CI and monitoring.

## Architecture

### 1. Infrastructure and observability — current lab

```mermaid
flowchart LR
    dev[Developer workstation] -->|Vagrant + Ansible| ctl[Control / build environment]
    ctl --> master[Kubernetes control plane]
    ctl -->|Build and distribute image| workers
    load[Locust load generator] -->|HTTP NodePort 30080| svc[Workload Service]
    subgraph k8s[Kubernetes cluster]
        master --> workers
        svc --> p1[Workload Pod]
        svc --> p2[Workload Pod]
        subgraph workers[Two worker nodes]
            p1
            p2
        end
        ms[Metrics Server]
        prom[Prometheus]
        graf[Grafana]
        prom --> graf
        p1 -->|Metrics| prom
        p2 -->|Metrics| prom
        ms -->|Resource metrics API| master
    end
```

The cluster separates control-plane responsibilities from workload execution. Metrics Server supplies resource metrics for Kubernetes commands and HPA; Prometheus stores time-series metrics for analysis, and Grafana provides dashboards. Locust generates reproducible HTTP workloads against the exposed application.

### 2. End-to-end target MLOps architecture

<img src="docs/images/mlops-architecture.svg" alt="End-to-end target MLOps architecture, from metric collection to forecasting, model registry and scaling" width="100%" />

```mermaid
flowchart TD
    ext[Bitbrains / Alibaba traces] --> prep[Data validation and preprocessing]
    live[Prometheus historical metrics] --> prep
    prep --> feat[Time-series feature engineering]
    feat --> train[Train and validate forecasting models]
    train --> tracking[MLflow experiment tracking]
    tracking --> gate{Model meets acceptance criteria?}
    gate -->|No| train
    gate -->|Yes| registry[Versioned approved model]
    registry --> api[Forecast inference service]
    live --> api
    api --> policy[Predictive scaling policy]
    policy -->|Bounded replica recommendation| kube[Kubernetes scale API]
    kube --> app[Workload replicas]
    app --> live
    api --> monitor[Model and data monitoring]
    monitor -->|Drift or degraded accuracy| train
    ci[Jenkins / CI pipeline] -.-> train
    dvc[DVC / versioned data artifacts] -.-> prep
```

This second diagram is a **target design**. The model registry, inference service, scaling policy and automated retraining loop still require implementation and validation.

## Technology stack

| Layer | Technology | Status |
| --- | --- | --- |
| Virtual infrastructure | Vagrant, local virtual machines | Operational lab |
| Configuration management | Ansible | Used for infrastructure/workload automation |
| Container runtime and orchestration | Kubernetes, containerd, kubectl | Operational |
| Image packaging | Docker / container image build workflow | Workload deployed |
| Application | Python HTTP workload | Operational |
| Kubernetes resource metrics | Metrics Server | Operational |
| Observability | Prometheus, Grafana, ServiceMonitor configuration | Monitoring operational |
| Load testing | Locust | Initial experiments completed |
| Data exploration | Python, Jupyter, pandas-oriented EDA | In progress |
| External traces | Bitbrains, Alibaba microservices | Explored / candidate sources |
| Modeling | Time-series baselines, tree-based regression candidates | Planned |
| Experiment tracking / registry | MLflow | Planned |
| Data and artifact versioning | DVC | Planned |
| Continuous integration | Jenkins | Planned |
| Model monitoring | Forecast error, data drift, service health | Planned |
| Scaling | Kubernetes HPA baseline; predictive controller | Comparative evaluation pending |

## Infrastructure and workload

### Cluster topology

| Component | Role |
| --- | --- |
| `k8s-master` | Kubernetes control plane and API access |
| Two worker nodes | Run application and cluster workloads |
| `mlops-server` | Build/control environment in the workload automation design |
| Developer workstation | Repository, local development and orchestration |

The recorded cluster had three Ready Kubernetes nodes and reported version `v1.36.6`. Node names and the exact version should be confirmed with `kubectl get nodes -o wide` in the current environment.

### Application deployment

The workload is deployed in the `workloads` namespace and is intentionally designed to generate observable CPU demand. Its Kubernetes Service exposes port `8000` through NodePort `30080`. The initial deployment used two replicas.

| Endpoint | Purpose |
| --- | --- |
| `/` | Basic application response |
| `/health` | Health endpoint |
| `/compute` | CPU-intensive computation; supports an iterations parameter in the workload design |
| `/metrics` | Prometheus-compatible instrumentation |

```mermaid
flowchart LR
    client[Locust / HTTP client] -->|NodeIP:30080| node[NodePort]
    node -->|Service port 8000| svc[kubescale-workload]
    svc --> pod1[Pod replica 1]
    svc --> pod2[Pod replica 2]
    pod1 -->|/metrics| p[Prometheus]
    pod2 -->|/metrics| p
```

The local image distribution design builds an image in the build environment, transfers it to worker nodes, imports it into containerd and deploys it without requiring a public registry. The initial manifest used `imagePullPolicy: Never`; each eligible node must therefore have the matching image available locally. A registry-based delivery workflow is a future improvement.

## Data engineering

### Data sources

| Source | What it represents | Role in this project |
| --- | --- | --- |
| [Bitbrains GWA-T-12](https://gwa.ewi.tudelft.nl/datasets/gwa-t-12-bitbrains) | Historical resource usage of virtual machines, including CPU and memory-related metrics | Initial time-series exploration and forecasting prototype |
| [Alibaba Cluster Trace Program](https://github.com/alibaba/clusterdata) | Public traces of large-scale cloud workloads; the microservices trace is relevant to service-level behavior | Alternative external dataset for exploring realistic application demand |
| Prometheus + Locust | Metrics produced by the project's own Kubernetes workload under controlled traffic | Target source for model training and evaluation in the local environment |

Public traces are not interchangeable with locally collected Kubernetes metrics. Bitbrains primarily describes virtual machines, while Kubernetes scaling operates on application Pods and their resource demands. Alibaba microservices traces also require schema, timestamp, aggregation and unit checks. Public data can support prototyping, but a model intended to scale the local workload must be validated on representative local measurements.

### Data pipeline

```mermaid
flowchart LR
    raw[Raw source data] --> check[Schema and quality checks]
    check --> clean[Timestamp normalization and cleaning]
    clean --> align[Resampling and entity alignment]
    align --> features[Lag and rolling features]
    features --> split[Chronological train / validation / test]
    split --> dataset[Versioned modeling dataset]
```

Data quality checks should cover duplicate timestamps within an entity, missing intervals, inconsistent sampling frequency, invalid or ambiguous units, outliers, constant signals and gaps. A workload spike is not necessarily an error: it may be the very behavior the model needs to forecast.

The project contains or has developed EDA notebooks for Bitbrains (single and multiple VMs) and Alibaba microservices. Notebook filenames shown below reflect the intended naming convention; downloaded notebook copies may have suffixes such as `(1)`.

### Proposed forecasting dataset

One row represents a workload or resource entity at a timestamp. For a one-minute aggregation interval, a five-minute horizon corresponds to five future observations. Other intervals require a different shift and consistent alignment.

| Field | Meaning |
| --- | --- |
| `timestamp` | Observation time, normalized to a consistent time zone |
| `entity_id` | Workload or VM identifier, depending on the source |
| `cpu_usage` | Current CPU consumption in a documented unit |
| `memory_usage` | Current memory consumption in a documented unit |
| `request_rate` | Observed application requests per second, when available |
| `replicas` | Observed replica count, when available |
| `cpu_lag_1`, `cpu_lag_5` | Earlier observations at defined intervals |
| `cpu_rolling_mean_5` | Trailing CPU average computed only from available history |
| `target_cpu_t_plus_5m` | CPU demand five minutes in the future |
| `target_memory_t_plus_5m` | Memory demand five minutes in the future |

These fields are a proposed feature contract, not a claim about the exact existing dataset columns. Missing source-specific fields must not be fabricated. Keep aggregate workload demand distinct from per-Pod usage and CPU utilization percentages.

## Machine learning and MLOps

### Forecasting task

The initial objective is supervised time-series regression: estimate workload CPU and memory demand at time `t + 5 minutes` using only observations available at time `t`. A workload-level forecast is preferable for computing required replica capacity, provided it is validated against per-Pod resource behavior.

Candidate models:

- **Persistence baseline:** predict that the latest observed demand remains unchanged.
- **Seasonal or rolling baseline:** use recent history or a repeated seasonal pattern when justified.
- **Tree-based regression:** learn nonlinear relationships from lag, rolling and traffic features; compare models before choosing a final estimator.
- **Advanced time-series models:** consider only when data volume, forecast accuracy and inference cost justify additional complexity.

Use chronological splits rather than random shuffling. Fit preprocessing on training data only, compute causal rolling windows and leave a sufficient gap around split boundaries where forecast targets could overlap. External trace testing does not replace a held-out local workload evaluation.

### Model lifecycle — target workflow

| Stage | Responsibility |
| --- | --- |
| Data versioning | DVC or an equivalent versioned manifest links datasets to code revisions. |
| Training | Reproducible feature pipeline, configuration, model fit and validation. |
| Tracking | MLflow records parameters, metrics, artifacts and model versions. |
| Promotion | Only models meeting documented acceptance criteria become deployment candidates. |
| Serving | A Python inference API returns predictions and relevant metadata. |
| CI | Jenkins runs tests and reproducible build/training checks as implemented. |
| Monitoring | Track prediction error, drift, inference latency and model version. |
| Retraining | Trigger a reviewed retraining process when evidence warrants it. |

The model pipeline should have a reliable baseline, schema validation and a documented rollback procedure before it is allowed to influence replica counts.

## Autoscaling strategy

### Reactive vs predictive scaling

<img src="docs/images/scaling-concept.svg" alt="Conceptual comparison of reactive and predictive scaling around an increase in demand" width="100%" />

*Illustrative concept, not measured scaling performance.*

Reactive HPA typically uses the ratio between observed and target metrics to calculate a desired replica count. Predictive scaling instead uses forecast demand to recommend capacity ahead of time. For a simplified CPU-based policy:

```text
recommended_replicas = ceil(predicted_total_cpu / target_cpu_per_replica)
```

Both terms must use the same CPU unit; the target per replica must be a validated safe operating capacity. If CPU and memory independently produce replica requirements, a policy can consider the larger recommendation only after validating that the workload scales appropriately across replicas.

The controller should apply minimum/maximum replica limits, scale-rate limits, stabilization windows, freshness checks and fallback behavior. On unavailable or unreliable predictions, the system must use a safe reactive strategy. Avoid running two independent controllers that write the same Deployment replica field: use one controller as the scaling authority, or expose predictive demand as an external metric to HPA after validating the integration.

## Repository structure

The following is a **working repository map**, reconstructed from the project work and target organization. It is not a verified filesystem listing; paths marked planned are proposals and other paths should be checked against the current checkout.

```text
kubescale-ai/
├── apps/
│   └── workload/
│       ├── main.py
│       ├── requirements.txt
│       └── Dockerfile
├── infrastructure/
│   ├── vagrant/                         # VM provisioning
│   └── kubernetes/
│       └── workloads/
│           └── workload.yaml.j2         # Workload manifest template
├── notebooks/
│   ├── 01_bitbrains_eda.ipynb
│   ├── 02_bitbrains_multi_vm_eda.ipynb
│   └── 03_alibaba_microservices_eda.ipynb
├── data/                               # Local data, ignored by Git
│   ├── raw/
│   ├── processed/
│   └── features/
├── tests/
│   └── load/
│       ├── locustfile.py
│       └── results/                    # Locust CSV results
├── configs/                            # Configuration files
├── docs/
│   └── images/                         # README visual assets
├── .gitignore
└── README.md
```

Ansible workload automation also uses a `roles/workload_app/` role (defaults and tasks) and a `playbooks/workload.yml` playbook under the project's Ansible layout. Confirm their parent directories in the local repository.

Future additions can include `src/` (data and training modules), `models/` (artifact references), inference and scaling applications, DVC pipeline definitions and a Jenkinsfile. They are not listed above as existing implementations.

## Getting started

### Prerequisites

- Linux development environment with sufficient CPU, RAM and disk for the virtual machines.
- Git, Vagrant and the configured virtualization provider.
- Ansible and SSH access to the lab nodes.
- Python 3, pip and a virtual environment for data and load-test tooling.
- A configured Kubernetes context with access to the lab cluster.

### 1. Open the project

```bash
cd ~/Documents/kubescale-ai
git status
```

If using a fresh checkout, clone the actual repository URL first. A public remote URL has not been included because it was not verified.

### 2. Start or inspect the virtual infrastructure

From the developer workstation:

```bash
cd ~/Documents/kubescale-ai/infrastructure/vagrant
vagrant status
vagrant up
```

For Ansible, use the existing inventory and playbooks in the repository. Inspect the paths before running a playbook:

```bash
cd ~/Documents/kubescale-ai
find infrastructure -type f \( -name '*.yml' -o -name '*.yaml' -o -name 'ansible.cfg' \) | sort
```

Run the workload playbook with your actual inventory path from the Ansible control environment. The generic command below is a template, not a verified exact path:

```bash
ansible-playbook -i <inventory-path> <path-to-playbooks/workload.yml>
```

### 3. Verify Kubernetes and monitoring

Run from `k8s-master` or another host with a working kubeconfig:

```bash
kubectl get nodes -o wide
kubectl get pods -A
kubectl get all -n workloads
kubectl top nodes
kubectl top pods -n workloads
kubectl get svc -A | grep -Ei 'prometheus|grafana'
kubectl get servicemonitors -A
```

### 4. Verify workload endpoints

The recorded lab used `192.168.56.21:30080`. Substitute a reachable node IP if your environment is different.

```bash
curl -fsS http://192.168.56.21:30080/health
curl -fsS http://192.168.56.21:30080/compute
curl -fsS http://192.168.56.21:30080/metrics | head
```

Useful inspection commands:

```bash
kubectl describe deployment kubescale-workload -n workloads
kubectl describe service kubescale-workload -n workloads
kubectl logs -n workloads deployment/kubescale-workload --tail=50
kubectl rollout status deployment/kubescale-workload -n workloads
```

### 5. Prepare the Python environment

```bash
cd ~/Documents/kubescale-ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy matplotlib jupyterlab locust
jupyter lab
```

Use existing pinned dependency files when available; the installation above is a minimal exploratory environment, not a locked project specification. Download datasets from their official sources into the corresponding local raw-data folders, and inspect notebook paths before running all cells. Do not commit large trace archives to Git.

### 6. Run a controlled load test

```bash
cd ~/Documents/kubescale-ai/tests/load
source ../../.venv/bin/activate
mkdir -p results

locust -f locustfile.py --headless \
  --host http://192.168.56.21:30080 \
  -u 10 -r 2 -t 2m \
  --csv results/reactive_high_v2 \
  --csv-full-history
```

`-u` is the number of simulated users; `-r` is the spawn rate per second; `-t` sets the duration. The CSV prefix is the name used in a recorded experiment, not proof that HPA was active. Record the actual replica strategy and HPA state alongside each run.

## Observability and experiments

### Monitoring signals

| Layer | Signals |
| --- | --- |
| Node | CPU usage, memory usage, readiness and resource pressure |
| Pod | CPU consumption, memory working set, restarts and readiness |
| Application | Request rate, errors and latency distribution |
| Scaling | Desired/available replicas, HPA events and scheduling delay |
| ML (planned) | Forecast error, prediction freshness, drift, inference latency |

Example PromQL for aggregate CPU usage in cores and memory working set in bytes, if the corresponding cAdvisor series are available:

```promql
sum(rate(container_cpu_usage_seconds_total{namespace="workloads",container!="",container!="POD",pod=~"kubescale-workload-.*"}[2m]))
```

```promql
sum(container_memory_working_set_bytes{namespace="workloads",container!="",container!="POD",pod=~"kubescale-workload-.*"})
```

Check scrape targets, labels and metric availability in your Prometheus instance. If monitoring discovery produces duplicate series, adjust the query or scrape configuration to avoid double counting. Application metric names depend on the implemented instrumentation.

### Recorded load-test observations

<img src="docs/images/load-test-results.svg" alt="Recorded Locust tests: request throughput and p95 latency for 2 and 10 simulated users" width="100%" />

| Metric | Initial fixed-replica test | Recorded 10-user test |
| --- | ---: | ---: |
| Simulated users | 2 | 10 |
| Duration | 2 min | 2 min |
| Requests | 239 | 1,171 |
| Failures | 0 | 0 |
| Throughput | ~2 req/s | ~9.79 req/s |
| p95 latency | 280 ms | 910 ms |

The increased latency in the higher-traffic run provides motivation for studying capacity management. These runs are preliminary observations, not a controlled comparison of reactive and predictive autoscaling. The scaling configuration of the 10-user run has not been independently verified. A zero-failure run does not establish production reliability or SLA compliance.

### Dashboard and screenshot gallery

Suggested evidence to add from the real lab as implementation progresses:

| Capture | Suggested file |
| --- | --- |
| Kubernetes nodes and workload Pods in Ready/Running state | `docs/images/cluster-status.png` |
| Grafana CPU, memory and replica-count dashboard | `docs/images/grafana-dashboard.png` |
| Prometheus scrape targets and query results | `docs/images/prometheus-targets.png` |
| Locust latency and throughput charts | `docs/images/locust-dashboard.png` |
| EDA plots and timestamp/data quality analysis | `docs/images/eda-results.png` |
| MLflow experiments and registered model (after implementation) | `docs/images/mlflow-experiments.png` |

<!-- Uncomment and extend after capturing actual screenshots:
![Kubernetes lab](docs/images/cluster-status.png)
![Grafana dashboard](docs/images/grafana-dashboard.png)
![Locust results](docs/images/locust-dashboard.png)
-->

## Evaluation and safety

A meaningful final comparison should run identical traffic profiles against three strategies: fixed replicas, reactive HPA, and predictive scaling. Repeat experiments, keep resource requests/limits and environment conditions consistent, record cold starts and use separate evaluation traces from model training.

| Evaluation dimension | Metrics |
| --- | --- |
| Forecast accuracy | MAE, RMSE, horizon-specific errors for CPU and memory |
| Application QoS | p50/p95/p99 latency, error rate, completed requests |
| Scaling behavior | Time to capacity, scaling events, replica oscillation |
| Resource efficiency | Replica-minutes, CPU and memory utilization, overprovisioning |
| Reliability | Behavior under stale data, missing forecasts, failed Pods and demand spikes |

Safety requirements include bounded replicas, conservative fallback, model promotion criteria, least-privilege RBAC for the scaling component, authenticated access as appropriate, and protection of monitoring endpoints and credentials. Do not expose the lab's NodePort or monitoring dashboards publicly without suitable access controls. Separate training and serving permissions from the ability to mutate workload replica counts.

## Roadmap

- [x] Establish project repository and local virtual infrastructure.
- [x] Deploy a multi-node Kubernetes cluster.
- [x] Configure Metrics Server, Prometheus and Grafana.
- [x] Deploy the instrumented workload with two initial replicas.
- [x] Execute initial Locust load tests.
- [x] Perform initial Bitbrains and Alibaba dataset exploration.
- [ ] Finalize dataset selection, schema and data quality rules.
- [ ] Collect and validate local time-series metrics under varied traffic patterns.
- [ ] Implement reproducible feature engineering and time-based dataset splitting.
- [ ] Train and benchmark forecasting baselines and candidate models.
- [ ] Integrate DVC and MLflow for reproducibility and model management.
- [ ] Implement the inference service and controlled predictive scaling integration.
- [ ] Integrate Jenkins CI and model monitoring.
- [ ] Compare fixed, reactive and predictive scaling with repeatable experiments.
- [ ] Publish verified results, dashboards and final documentation.

## Limitations

- This is a local engineering lab, not a production-grade or highly available Kubernetes platform.
- External traces may differ from the CPU, memory and traffic patterns of the deployed workload.
- The recorded benchmarks do not establish that predictive scaling outperforms HPA.
- Model performance, scaling efficiency and operational benefits remain to be measured.
- Infrastructure commands, manifest paths and notebook names may change as the project evolves.
- Dataset redistribution is subject to the original providers' terms. Keep raw traces, secrets, local virtual-machine state and generated large artifacts out of Git. Verify the project's license before redistributing its code; no license is asserted here.

## References

- [Kubernetes Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [Kubernetes resource metrics pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Prometheus documentation](https://prometheus.io/docs/)
- [Grafana documentation](https://grafana.com/docs/)
- [Locust documentation](https://docs.locust.io/)
- [Bitbrains trace](https://gwa.ewi.tudelft.nl/datasets/gwa-t-12-bitbrains)
- [Alibaba Cluster Trace Program](https://github.com/alibaba/clusterdata)
- [MLflow](https://mlflow.org/docs/latest/)
- [DVC](https://dvc.org/doc)
- [Jenkins](https://www.jenkins.io/doc/)

## Author

**Mohamed Amine Salhi** — Data Engineering student, with an interest in cloud-native infrastructure, DevOps, Machine Learning and MLOps.

---

<p align="center"><strong>KubeScale AI</strong> · Observe → Learn → Predict → Scale</p>
