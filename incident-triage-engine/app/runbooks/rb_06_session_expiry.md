# Runbook: Stale Auth Token Redirect Loop (ERR_403_TOKEN_EXPIRED)

**Symptoms:** User is repeatedly logged out when opening dashboard links; browser console logs `ERR_403_TOKEN_EXPIRED`.

**Root Cause:** Refresh token rotation failed due to clock skew or stale browser cookies after password reset.

**Resolution:** After approval, call `revoke_stale_sessions`. The user then signs in again to get a fresh JWT pair.