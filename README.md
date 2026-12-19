# LocalKart — Monsoon Meltdown (Track 1)

Welcome to **Track 1** of **Observability Hackathon 2026 (Grafana & Friends Mumbai)**.

**LocalKart** is a Mumbai food and grocery delivery platform running across eight microservices wired to an OpenTelemetry and Grafana LGTM observability stack (`OTel Collector`, `Prometheus`, `Loki`, `Tempo`, `Grafana`, plus optional `Pyroscope`). It is a monsoon evening order surge—latency is climbing, orders are failing or breaking silently, and Grafana starts completely blank so your team can investigate, instrument, alert, and fix the system end-to-end.

Start by reading [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md) for the exact deliverables and judging expectations, and review [.github/CODE_OF_CONDUCT.md](.github/CODE_OF_CONDUCT.md) before you begin.

---

## Quickstart

Make sure **Docker Desktop** (or OrbStack) with Docker Compose is running, then launch the stack from the repository root:

```sh
# Standard stack (Storefront + 8 microservices + LGTM)
docker compose up -d

# Recommended: include continuous profiling (Pyroscope at http://127.0.0.1:4040)
docker compose --profile profiling up -d
```

Wait ~20–30 seconds for traffic and telemetry to populate, then open:

| Service | URL | Notes |
| --- | --- | --- |
| **LocalKart Storefront** | http://localhost:8080 | INR (`₹`) catalog and checkout flow |
| **Grafana** | http://localhost:3000 | Login: `admin` / `admin` (override via `GRAFANA_ADMIN_PASSWORD`) |
| **Pyroscope UI** *(with `--profile profiling`)* | http://127.0.0.1:4040 | Continuous heap and CPU runtime profiles (`pprof`) |

> Grafana has **Prometheus**, **Loki**, and **Tempo** pre-connected, plus an optional **Pyroscope** datasource for profiling. The workspace's four Monsoon dashboards and Grafana Unified Alerting rules are provisioned from `observability/`.

---

## Useful Commands

### Start the provisioned observability stack
From this `LocalKart` directory:

```sh
docker compose up --build -d
```

From the parent hack workspace, the root `docker-compose.yaml` includes this same
stack, so `docker compose up --build -d` works there too. Grafana is at
http://localhost:3000 (`admin` / `admin` by default). Open the **LocalKart**
folder to find Overview, Metrics, Logs, and Traces; all four preserve the time
range and share environment/service/instance selectors where those labels exist.

The provisioning files are:

- `observability/compose/dashboards.yaml` and `observability/dashboards/*.json`
- `observability/compose/datasources.yaml`
- `observability/compose/prometheus.yaml` and `observability/compose/grafana-alerts.yaml`

Dashboard JSON is generated with:

```sh
python observability/generate_dashboards.py
```

To verify, open **Connections → Data sources** and check Prometheus, Loki, and
Tempo (check Pyroscope after enabling the profile); then open the **LocalKart**
folder and **Alerting → Alert rules**. Prometheus scrape targets are visible at
http://localhost:9090/targets. To exercise error and latency panels, use the
included background load or increase it with the surge command below.

If Loki panels are empty and Alloy logs `error sending batch, will retry` or
`context deadline exceeded`, check `docker compose ps` and
`docker compose logs --tail 100 loki alloy`; Alloy must be able to reach Loki
before log-derived panels and log alerts can evaluate. An empty trace-ID
waterfall is expected until a trace is selected—use the Failed/Slow trace
tables and click a trace row to open its waterfall.

RED panels are based on the Collector's `traces_span_metrics_*` span metrics.
Redis USE panels use the bundled Redis exporter. Dashboard SLO panels use
PlaceOrder RPC spans as a **proxy**, not a confirmed-order SLI; the rolling
one-hour budget is for the demo only. Prometheus retention is 8h, so extend
retention before relying on a long-window SLO. Order outcome/value counters,
per-container CPU/RSS, Go runtime, and database-pool metrics are not currently
emitted; the dashboard calls these gaps out rather than querying nonexistent
series. See `observability/business-metrics-example.md` before adding the
authoritative order counter. `observability/triage-runbook.md` maps each planted
fault to the evidence to capture and the relevant Grafana views.

To inspect the planted catalog memory leak, start the optional profiling stack:

```sh
docker compose --profile profiling up -d pyroscope profile-scraper
```

Grafana also provisions the **LocalKart · Pyroscope Profiles** dashboard from
`observability/dashboards/05-localkart-pyroscope-runtime.json`. With the
profiling profile running, open Grafana and select that dashboard to inspect
the product catalog heap flame graph and compare profile windows. It uses the
provisioned `Pyroscope` datasource at `http://pyroscope:4040`.

Then open http://localhost:4040 and inspect `productcatalogservice` heap
profiles during sustained load. Alert rules evaluate in Grafana Unified
Alerting; configure a contact point and notification policy in Grafana before
expecting external delivery.

### Retry-amplification mitigation and verification
`checkoutservice.chargeCard` now makes one payment call and does not blindly
retry it: the payment API has no idempotency key, so retrying an ambiguous
`UNAVAILABLE` response can duplicate a charge as well as amplify load. Rebuild
the service and run the same surge profile before/after a change:

```sh
docker compose up -d --build checkoutservice
MONSOON_SURGE=1 USERS=25 RATE=3 docker compose up -d loadgenerator
docker compose logs --since=5m checkoutservice
```

In the dashboard compare checkout-to-payment client spans and checkout log
events (`fault=payment_retry` before the mitigation versus
`fault=payment_unavailable` after). Verify there is at most one Charge call per
PlaceOrder attempt after the change. Payment failures themselves remain
observable and are not hidden; a real retry should only be reintroduced with a
stable idempotency key and bounded backoff.

### Simulate a Monsoon Order Surge
The default background load uses `7` simulated users at `1` user/s. Once you want to stress-test your dashboards, SLOs, and fixes under heavy monsoon traffic:

```sh
MONSOON_SURGE=1 USERS=25 RATE=3 docker compose --profile profiling up -d loadgenerator
```

*(Note: test checkouts via browser or script require a valid-format card number such as `5105105105105100`.)*

### Rebuild a Service After Fixing Code
Whenever your team patches one of the microservices under `src/`, rebuild and restart just that service:

```sh
docker compose --profile profiling up -d --build <service-name>
```

### Pull / Stop / Reset
```sh
docker compose pull        # Fetch latest prebuilt multi-arch images (amd64 & arm64)
docker compose down        # Stop containers while preserving telemetry volumes
docker compose down -v     # Stop containers and wipe telemetry/state volumes
```

*(If your local Docker environment hits a TLS proxy issue during a custom build, run `DOCKER_BUILDKIT=0 docker compose build <service-name>`.)*

---

## Architecture & Telemetry Reference

- **Application services (`src/`):** `frontend`, `checkoutservice`, `cartservice`, `redis-cart`, `productcatalogservice`, `currencyservice`, `paymentservice`, `shippingservice`, plus `loadgenerator`.
- **Observability configs (`observability/compose/`):** OpenTelemetry Collector exports span metrics (`traces_span_metrics_calls_total`, `traces_span_metrics_duration_milliseconds_bucket` with exemplars) and service graphs to Prometheus, traces to Tempo, and container JSON logs (`trace_id` / `span_id`) via Grafana Alloy to Loki.
- **Grafana MCP (`mcp-grafana`):** Track 1 requires connecting an MCP-compatible AI client to your local Grafana instance for live telemetry triage:

  ```json
  {
    "mcpServers": {
      "grafana": {
        "command": "mcp-grafana",
        "args": ["-t", "stdio"],
        "env": {
          "GRAFANA_URL": "http://localhost:3000",
          "GRAFANA_USERNAME": "admin",
          "GRAFANA_PASSWORD": "admin"
        }
      }
    }
  }
  ```

---

## Ground Rules for Participants

- **Work locally in your own workspace or private team copy.** Do **not** push your dashboards, solutions, or PRs back to this starter repository.
- Follow the [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md) rubric: simply starting the containers without correlating signals, building SLIs/SLOs and alerts, fixing root causes, and handling the live second fault during judging will not qualify.
- Original upstream attributions are kept in [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).
