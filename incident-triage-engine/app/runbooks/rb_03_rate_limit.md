# Runbook: API Burst Throttling (ERR_429_RATE_LIMIT)
**Symptoms:** API calls fail with HTTP 429 (`ERR_429_RATE_LIMIT`); `api_rate_limit_exceeded == True` on STARTER tier accounts.

**Root Cause:** STARTER plan allows 60 requests/minute. Client webhook loop exceeded burst quota.

**Resolution:** Advise customer to add exponential backoff (starting at 2 seconds) or upgrade to PRO tier (600 requests/minute).