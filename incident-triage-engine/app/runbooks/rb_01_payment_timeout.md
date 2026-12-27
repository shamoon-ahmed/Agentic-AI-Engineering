# Runbook: Payment Gateway Timeout (ERR_504_TIMEOUT)

**Symptoms:** Checkout screen freezes or spins during payment retry; error code `ERR_504_TIMEOUT` logged by billing-worker.

**Root Cause:** Upstream payment processor failed to respond within 10s, leaving `payment_lock = 1` on the customer record to prevent double-charging.

**Resolution:** Verify `account_status == ACTIVE` and `payment_lock == 1` in customer database, then call `reset_payment_lock` so the user can retry checkout.