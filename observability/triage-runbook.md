# Monsoon Meltdown triage runbook

Use the Overview dashboard to find the first failing signal, then carry the
same time range and service into Logs/Traces. Do not invent or reuse trace IDs:
copy a live `trace_id` from a relevant Loki event and open that ID in Tempo.

| Planted fault | Evidence to capture | Correlated view |
| --- | --- | --- |
| Slow catalog lookup | Long `productcatalogservice` server span / `GetProduct` operation; identify the slow child span in a checkout waterfall. | Metrics p95 → Traces slow traces → Tempo waterfall |
| Catalog memory leak | Heap profile grows across equivalent load windows for `productcatalogservice`. | Start `--profile profiling`, open Pyroscope at `http://localhost:4040`, select the service and compare heap profiles |
| Intermittent payment failure | `paymentservice` log field `fault=processor_unavailable`, gRPC error spans, and the corresponding checkout failure. | Logs → Traces; correlate the shared `trace_id` |
| Retry amplification (before mitigation) | Checkout log field `fault=payment_retry` repeated for a payment call, plus multiple payment client spans in the same checkout trace. | Logs and Tempo waterfall |
| Silent INR total mismatch | Checkout log `fault=inr_total_mismatch` while the PlaceOrder RPC can be successful; inspect `charged_units` and currency. | Logs → trace; do not treat transport success as a correct order |

After the retry mitigation, checkout makes one Charge call per PlaceOrder
attempt because Charge lacks an idempotency key. Confirm that retry events stop
and that payment failures remain visible; compare equivalent load windows
before making a recovery claim. `FAULT_PAYMENT_FAILURES` and the silent INR
fault remain intentionally enabled in the Compose challenge stack.

For live AI triage, configure the MCP client in `README.md` to use
`http://localhost:3000` with the local Grafana credentials. Keep the Grafana
container reachable from the MCP process; `localhost` inside another container
would refer to that container, not the host.
