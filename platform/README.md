# KubeScale AI — Observability Platform

A read-only Next.js dashboard for the KubeScale AI engineering lab. Seven pages, responsive dark/light themes, charts, source status indicators and a server-side API. The UI uses Tailwind CSS, local shadcn-style primitives, Lucide icons and Recharts. No component generator is required.

## Quick start (physical Ubuntu host)

Requires Node.js 22 (at least 22.13 for the included Node TypeScript tests), npm and internet access to npm registry. Extract this folder into `~/Documents/kubescale-ai/platform` or run it independently.

```bash
cp .env.example .env.local
npm install
npm test
npm run typecheck
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open http://localhost:3000. If Grafana already uses port 3000, use `--port 3001` instead. The included environment example starts in **demo mode**, with illustrative data clearly labeled and no invented benchmark results. No cluster modifications, training, or benchmark execution are performed by the app.

## Connect to your real lab

Keep the benchmark running. On the physical host, open two separate terminals for the existing tunnels (skip if already running):

```bash
cd ~/Documents/kubescale-ai/infrastructure/vagrant
vagrant ssh k8s-master -c 'kubectl port-forward -n monitoring svc/kubescale-monitoring-prometheus 9090:9090' -- -L 9090:127.0.0.1:9090
```

```bash
cd ~/Documents/kubescale-ai/infrastructure/vagrant
vagrant ssh k8s-master -c 'kubectl port-forward -n ml-serving svc/kubescale-prediction 8001:8001' -- -L 8003:127.0.0.1:8001
```

Edit `.env.local` in the platform folder:

```dotenv
PLATFORM_MODE=live
PROMETHEUS_URL=http://127.0.0.1:9090
MLFLOW_URL=http://192.168.56.10:5000
JENKINS_URL=http://192.168.56.10:8080
JENKINS_USER=your_read_only_jenkins_username
JENKINS_API_TOKEN=your_read_only_jenkins_api_token
PREDICTION_URL=http://127.0.0.1:8003
KUBE_API_URL=
KUBE_API_TOKEN=
```

Use Jenkins user settings → Security → API Token to generate a token for an account with read-only access to the three jobs and their artifacts. Never commit the token. If Jenkins allows anonymous read access, leave both Jenkins credential variables empty. Restart Next.js after editing environment variables.

### Optional Kubernetes API connection

Without `KUBE_API_URL`, the app uses kube-state-metrics through Prometheus for limited node, Pod and HPA inventory. HPA mode, actual conditions, Pod phases/restarts and events require Kubernetes API access. Prefer an authenticated HTTPS endpoint using a dedicated read-only Kubernetes identity with get/list permissions for nodes, Pods, events and HPAs. Configure `KUBE_API_URL` and `KUBE_API_TOKEN`; the certificate must be trusted by Node (use `NODE_EXTRA_CA_CERTS` for a private CA, never disable TLS verification).

For a **temporary local lab demo only**, if you understand that `kubectl proxy` inherits the current kubectl identity (which may be administrator), you can use a loopback-only SSH tunnel on a trusted single-user machine. Do not publish this proxy, forward it to other machines, or run the dashboard on an externally reachable interface. Stop the tunnel after the demo.

```bash
cd ~/Documents/kubescale-ai/infrastructure/vagrant
vagrant ssh k8s-master -c 'kubectl proxy --address=127.0.0.1 --port=8004' -- -L 8004:127.0.0.1:8004
```

Set `KUBE_API_URL=http://127.0.0.1:8004` and leave `KUBE_API_TOKEN` blank. Restart the app. The application uses fixed read-only GET paths; this is not a substitute for limiting the upstream identity itself.

### Verify integrations

```bash
curl -fsS http://127.0.0.1:9090/-/ready
curl -fsS http://127.0.0.1:8003/model
curl -fsS http://192.168.56.10:5000/health
curl -fsS http://127.0.0.1:3001/api/health
curl -fsS http://127.0.0.1:3001/api/data/autoscaling | python3 -m json.tool
```

Adjust the dashboard port if needed. The JSON `sources` field shows individual connection status. Live mode never silently falls back to synthetic values. Missing series appear as unavailable; invalid or stale forecasts are excluded. A successful API connection is not a guarantee of data freshness for every upstream series.

## Pages

| Page | Contents |
|---|---|
| Overview | Current CPU, forecast, replicas, RPS, source health, active model, builds, alerts |
| Infrastructure | Configured VM topology, discovered nodes and allocatable resources, observed Pods |
| Live Autoscaling | CPU history aligned to forecast target time, replica history, forecast validity/age, latency, throttling, theoretical recommendations, actual HPA status and events |
| Model Registry | MLflow model versions, aliases, associated run metrics and parameters, model serving feature contract |
| MLOps Pipelines | CI/CD, CT and benchmark workflow diagrams, latest eight builds per job with links |
| Benchmarks | Latest completed build's real comparison.json, latency chart, percentage changes, replica evolution, status including incomplete results |
| Architecture | Interactive component explanations and runtime/delivery flows |

The dashboard uses the existing metric and job names from the lab. Inference metrics are in millicores; the Prometheus forecast is in cores and is multiplied by 1000. Forecast observations are aligned using the source timestamp plus 300 seconds. HPA recommendations are simplified estimates with the project's 100 mCPU reactive target, not replicas actually requested by Kubernetes. Actual HPA status is displayed separately. The experimental model is not production-approved. There is no management center, model promotion, Kubernetes mutation, database, or hidden write operation.

Benchmark results are read from the latest completed `KubeScale-AI-Benchmark` build under `reports/benchmark/<build-number>/comparison.json` and optional per-mode `replicas.csv`. If the benchmark is still running, its status appears in build history; if no completed artifact exists, the comparison remains empty. A failed/partial comparison is marked as such. The app does not manufacture missing data. Node current CPU/RAM usage, historical latency curves, and SHAP importance are not implemented in this first version; the existing Grafana/MLflow interfaces remain available for deeper investigation.

## Build / Docker

```bash
npm run build
npm run start -- --hostname 127.0.0.1 --port 3001
```

Dockerfile is included (standalone Next.js output, non-root user). After your first successful npm install, commit `package-lock.json` to pin dependencies for reproducible builds. The archive does not contain a lockfile because registry access was unavailable during creation.

```bash
docker build -t kubescale-platform:0.1.0 .
# Linux host networking lets the app reach existing localhost tunnels.
# HOSTNAME overrides the image default to keep access loopback-only.
docker run --rm --network host --env-file .env.local -e HOSTNAME=127.0.0.1 -e PORT=3001 kubescale-platform:0.1.0
```

Do not expose the dashboard or any upstream service publicly. It has no application login or authorization layer yet; intended for a trusted private local lab. A shared deployment needs authentication, TLS, constrained read-only identities, and network policies. Jenkins CI/CD integration of the dashboard itself is a subsequent deployment step, not a modification to existing cluster jobs in this package.

## Validation

Four pure TypeScript unit tests cover forecast alignment, stale/invalid input handling, replica bounds and benchmark deltas. Run `npm test`. The complete Next.js build and live integration tests must be run on the host with dependency access and active services. This archive contains source code, not node_modules.

## API references

- Next.js server-side environment variables: https://nextjs.org/docs/app/guides/environment-variables
- Jenkins Remote API: https://www.jenkins.io/doc/book/using/remote-access-api/
- MLflow REST API: https://mlflow.org/docs/latest/api_reference/rest-api.html
- Prometheus HTTP API: https://prometheus.io/docs/prometheus/latest/querying/api/
