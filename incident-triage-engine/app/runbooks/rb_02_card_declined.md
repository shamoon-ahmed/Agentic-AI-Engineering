# Runbook: Subscription Suspended After Card Failure (ERR_CARD_DECLINED)

**Symptoms:** User cannot access workspace features; billing logs show `ERR_CARD_DECLINED` and `account_status == SUSPENDED`.

**Root Cause:** Three consecutive renewal charge attempts failed due to expired or insufficient card funds.

**Resolution:** Do NOT clear payment locks manually. Instruct the customer to update their payment method in Billing Settings to trigger automatic reactivation.