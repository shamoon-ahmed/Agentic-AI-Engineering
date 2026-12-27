# Runbook: Incoming Webhook Verification Failure (ERR_401_HMAC_MISMATCH)

**Symptoms:** Third-party webhook deliveries fail with HTTP 401 (`ERR_401_HMAC_MISMATCH`).

**Root Cause:** Endpoint signing secret was rotated in the dashboard without updating the environment variable `WEBHOOK_SECRET`.

**Resolution:** Copy the active signing secret from Developer Settings and restart the webhook consumer service.