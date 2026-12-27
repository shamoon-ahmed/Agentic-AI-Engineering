# Runbook: Stale Auth Token Redirect Loop (ERR_403_TOKEN_EXPIRED)

**Symptoms:** User is repeatedly logged out when opening dashboard links; browser console logs `ERR_403_TOKEN_EXPIRED`.

**Root Cause:** Refresh token rotation failed due to clock skew or stale browser cookies after password reset.

**Resolution:** Have the user clear site cookies for `app.example.com` and sign in again to issue a fresh JWT pair.