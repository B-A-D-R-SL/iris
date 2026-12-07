<!-- AI contribution: 50% or more AI-generated -->

# Headless authentication routing

Iris uses `/api/auth/...` as its authentication prefix. The backend uses
**django-allauth headless** with `HEADLESS_CLIENTS = ("browser",)`.
Only `/api/auth/browser/v1/...` routes are enabled. App-client routes under
`/api/auth/app/v1/...` are disabled and return 404.

The backend mounts `allauth.headless.urls` **once**, at `/api/auth/`.
The former `/_allauth/` development route has been removed to avoid duplicate
Django URL namespaces. US-01 uses the browser sign-in and sign-out operations;
`/api/me/` supplies the current profile. US-02 opens browser sign-up
(`.../auth/signup`) with mandatory email confirmation (`.../auth/email/verify`);
see the [accounts module](../../backend/modules/accounts/README.md#online-sign-up-us-02).
MFA enrollment remains later work (US-09, Release 2).

US-03 supplies `/forgot-password` and `/reset-password/:key` in French and
English. Allauth's browser `/api/auth/browser/v1/auth/password/request` returns
the same HTTP 200 response for known, unknown and inactive email addresses.
The `.../auth/password/reset` route uses the accounts module's small allauth
subclass to lock the target account and revalidate its emailed key before
replacing the password. It remains public to all roles with that capability;
a signed-in session alone grants no authority over another account.
The key is single-use and valid for 3600 seconds. Links use the configured
application origin and the existing queued `password_reset` email template.
On opening a link, the browser keeps its key in memory and replaces the address
with `/reset-password`. After reloading, reopen the email link or request a new one. Reset
requests are limited to 20 per minute per IP and five per hour per email address.

Successful anonymous reset returns allauth's resulting unauthenticated session
(HTTP 401, `meta.is_authenticated: false` and the login flow), not an error.
An already authenticated session returns HTTP 200; resetting its own account
invalidates that session on its next request. The frontend refreshes its current
profile after completion and never signs in automatically. Invalid keys/passwords
return 400, missing CSRF returns 403, and native throttling returns 429.
Dedicated `backend/modules/accounts/tests/password_reset/test_api.py` coverage
checks every role and anonymous callers, supplementing the general endpoint
sweep's allauth exemption.

US-02 supplies `/sign-up` and `/verify-email/:key` in French and English, and the
welcome and sign-in pages link to `/sign-up`. A successful sign-up (HTTP 401 with a
pending `verify_email` flow, the same answer for a new or an existing email) shows
"check your email" instead of signing in. The confirmation page keeps the key in
memory, replaces the address with `/verify-email` and confirms only when the person
presses the button, so mail scanners opening the link confirm nothing. HTTP 200
means this browser is now signed in: the frontend reloads the profile and opens the
role's home. If that reload fails, the page still says the email is confirmed and
offers to sign in (the warning `email_confirmation_profile_unavailable` is logged);
if the visitor has left the page meanwhile, it does not redirect them. HTTP 401 means
the email is confirmed and the person signs in next.
Signing in to an unconfirmed account answers the same pending flow; the sign-in page
shows its own message (`email_unconfirmed`): the emailed link stays valid 24 hours, and
signing in again after 3 minutes sends a new one (allauth sends at most one every 3 minutes).

FIX-14 removes the dormant frontend two-factor API request and code-entry step
until US-09 supplies the server flow. `allauth.mfa` is not installed. An unexpected
`mfa_authenticate` challenge shows the translated unavailable error, leaves the
user on sign-in and sends no request to an unsupported two-factor endpoint.

The frontend calls `/api/auth/browser/v1/auth/login` and
`/api/auth/browser/v1/auth/session`. It sends the CSRF cookie value in
`X-CSRFToken` for state-changing requests, and the backend uses HttpOnly,
SameSite=Lax session cookies. `GET /api/me/` uses session authentication.
The allauth routes are not included in the DRF OpenAPI schema. Enabling app-client
authentication is a future team decision; its routes are unavailable today.

## Rate-limit responses

Authentication routes use allauth rather than DRF's shared exception handler.
The browser login action's IP limit returns HTTP 429 with `{"status": 429}`,
without a `Retry-After` header or the DRF `code/message/fields` envelope. The
frontend safely maps that response to its translated `unavailable` error.

Failed-credential lockouts are a different allauth response: HTTP 400 with
`status: 400` and an `errors` entry whose `code` is `too_many_login_attempts`.
The frontend maps that code to its translated `locked` error. Backend tests
exercise both response shapes; a frontend test covers the native HTTP 429.

Production's `ALLAUTH_TRUSTED_PROXY_COUNT` controls allauth's client IP selection
separately from DRF's `DRF_NUM_PROXIES`. See
[production proxy configuration](production-settings.md#https-and-trusted-proxies)
before deploying behind Azure.
