# Checkout latency spike

Service: checkout-api
Symptoms: rising p95 latency, rising error rate, elevated database connection usage, degraded cache hit ratio

## Immediate objectives
1. Reduce customer-visible latency.
2. Protect the primary database from saturation.
3. Preserve the ability to roll back safely.

## Safe first actions
- Confirm whether a deploy or config change landed in the last 30 minutes.
- Freeze further deploys to checkout-api.
- Inspect connection pool settings and request fan-out behavior.
- Reduce expensive background jobs if they share the same database tier.

## Mitigation path
- Shift non-critical traffic away from the hottest region if possible.
- If the latest release correlates strongly with the spike, prepare rollback.
- If cache miss rate is elevated, invalidate only the affected key family instead of global flush.
- Add temporary queue back-pressure on retry-heavy downstream calls.

## Approval conditions
Human approval is required if the action involves rollback on the revenue path, database failover, or traffic shift above 25 percent.

## Rollback notes
- Roll back to the previous healthy image tag.
- Confirm schema compatibility before rollback.
- Verify checkout success rate and p95 latency for 15 minutes after rollback.
