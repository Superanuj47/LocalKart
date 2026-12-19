# Add an authoritative checkout outcome metric

The dashboard deliberately does not treat a successful RPC as a successful
customer order. To add a terminal business signal, emit one bounded-cardinality
counter event for each `PlaceOrder` attempt from `src/checkoutservice`.

The service currently has only the OTel tracing exporter. Add the matching OTel
metric exporter and SDK packages (keep their versions aligned with the OTel
version in `src/checkoutservice/go.mod`):

```sh
cd src/checkoutservice
go get go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetricgrpc@v1.46.0
go get go.opentelemetry.io/otel/sdk/metric@v1.46.0
```

Initialize an OTLP metric exporter/periodic reader and register it before
starting the gRPC server. The Collector already has an OTLP metrics pipeline:

```go
import (
    "context"
    "go.opentelemetry.io/otel"
    "go.opentelemetry.io/otel/attribute"
    "go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetricgrpc"
    "go.opentelemetry.io/otel/metric"
    sdkmetric "go.opentelemetry.io/otel/sdk/metric"
    "google.golang.org/grpc"
)

var orderOutcomes metric.Int64Counter

func initOrderMetrics(ctx context.Context, collectorConn *grpc.ClientConn) error {
    exporter, err := otlpmetricgrpc.New(ctx, otlpmetricgrpc.WithGRPCConn(collectorConn))
    if err != nil {
        return err
    }
    reader := sdkmetric.NewPeriodicReader(exporter)
    provider := sdkmetric.NewMeterProvider(sdkmetric.WithReader(reader))
    otel.SetMeterProvider(provider)
    orderOutcomes, err = otel.Meter("localkart/checkout").
        Int64Counter("orders", metric.WithDescription("Terminal checkout outcomes"))
    return err
}
```

In `PlaceOrder`, record exactly once on every return path. A deferred recorder
keeps failures from different checkout stages counted consistently:

```go
outcome, stage := "failed", "prepare"
defer func() {
    orderOutcomes.Add(ctx, 1, metric.WithAttributes(
        attribute.String("outcome", outcome),
        attribute.String("failure_stage", stage),
    ))
}()
// Set stage before each phase: prepare, payment, shipping.
// Immediately before the successful return:
outcome, stage = "confirmed", "none"
```

Use only the bounded labels shown. Never attach user, order, card, email,
product, or trace IDs to metric labels. After rebuilding `checkoutservice`,
verify the translated Prometheus series in Grafana Explore before adding a
business SLI panel or alert. OTel counter export naming/units should be verified
against the deployed Collector version; do not assume an order SLI exists until
the series is present.
