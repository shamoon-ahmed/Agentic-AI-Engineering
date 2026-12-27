# Runbook: Primary Database Connection Exhaustion (ERR_503_POOL_TIMEOUT)

**Symptoms:** Intermittent HTTP 503 errors (`ERR_503_POOL_TIMEOUT`) across all read/write endpoints during traffic spikes.

**Root Cause:** Long-running analytics queries held connections open longer than `pool_timeout=30s`.

**Resolution:** Terminate idle queries exceeding 60s and scale PgBouncer pool size from 50 to 100.