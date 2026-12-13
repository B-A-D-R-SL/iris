<!-- AI contribution: 50% or more AI-generated -->
# Accounts module

**Owner pair:** Platform & setup
**Status:** US-01 browser sign-in, sign-out, and current-user endpoint implemented; US-08 language choice implemented; US-04 invitation acceptance backend and public page implemented; US-02 online sign-up with email confirmation implemented; issuing workflows pending

## Responsibility

Own the accounts feature boundary within the Iris modular monolith.

## Layers

- `api/`: HTTP validation, permissions, and routing
- `services.py`: Public write operations and transactions
- `queries.py`: Public read-only operations
- `models.py`: Module-owned Django models
- `tests/`: Domain, service, and API tests

## Public functions

The module owns `User` and `Invitation`, serves the authenticated `GET /api/me/`
and `PATCH /api/me/` (language only, US-08) endpoints, and enforces browser sign-in
limits through its allauth adapter.

`change_language(user, language)` saves `fr` or `en` as `preferred_language`,
refuses anything else (`invalid_language`), logs `language_changed` after commit
with no user details when the language actually changes, and always sends `language_changed(user=..., language=...)` inside
the transaction so households keeps the holder's file in the same language
(BR-LANG-002, BR-LANG-003). `queries.account_for_email` includes the account's
`preferred_language` for that purpose.
Anonymous visitors create beneficiary accounts online and confirm their email (US-02, below).
Only the browser headless client is enabled; `/api/auth/app/v1/` routes return 404.
The `AuthCache` stores failed-attempt counters in PostgreSQL so workers share
the five-attempt, 15-minute lockout. The Django admin uses
`RateLimitedAdminAuthenticationForm` and shares that limit with browser sign-in.

The role enum is `UserRole` in `roles.py`, so model constraints can use the
role groups without a circular import. Other modules import it from `queries`,
because import-linter keeps `roles.py` private to accounts. `User` has no
`Role` alias: `user.Role`, mistyped for `user.role`, would compare the enum
class instead of the value (FIX-31). `queries.STORE_ROLES` and
`queries.STAFF_ROLES` expose immutable groups of `UserRole`.
`queries.is_admin(user)` checks an active, authenticated admin.

Invitation services:

- `create_invitation(email, first_name, last_name, role, store=None, invited_by=None)`
  saves the invited identity, role and optional store. It generates a token from
  32 random bytes, stores only its unique SHA-256 hash, and returns the raw token
  for the caller's email. The saved expiry uses the active
  `invitations.expires_after_days` RuleSet value (default seven days); new rule
  versions affect only future invitations. This service does not send email.
  Missing or invalid lifetime configuration raises `invitation_unavailable`.
- `accept_invitation(token, password)` validates the saved expiry, one-use token
  and configured sign-up password rules. Standard acceptance creates an active user
  from the invitation and records `accepted_at`. Existing active or inactive
  accounts whose confirmed sign-in email is the same are refused
  case-insensitively, without changes to them. An online account whose sign-in
  email nobody confirmed is replaced, unless records it holds block its deletion:
  then acceptance is refused (`email_already_registered`) and rolls back, so the
  invitation stays unused (US-02, BR-SIGNUP-005). If another account had verified
  the invited email as an extra address, that copy is set unverified, as in
  migration 0007. Acceptance does not sign in or switch the browser session.
- `create_store_team_invitation(...)` also supports inviting a staff member
  previously removed through the same store's Team screen. Acceptance rechecks
  the bound account and removal event, sets a new password and restores access
  to the same account. Previous sessions stay invalid.
- `create_invitation(..., household_id=...)` (US-93) names the walk-in file the
  account will hold (`Invitation.household`, no reverse accessor). Accepting such
  an invitation sends `invitation_accepted(user=..., household_id=...)` inside the
  acceptance transaction; households links the account, and a refusal there (for
  example `household_already_linked`) rolls the new account back. Accounts never
  imports households: the link travels through this signal.
- `reissue_store_manager_invitation(...)` expires prior unaccepted manager
  invitations under lock and creates a new token. The active-admin caller in
  stores locks the approved application; failed issuance rolls back old-link
  expiry. The caller queues the new link through notifications.

`queries.invitation_is_usable(token, email)` exposes a public boolean for the
notification worker's invitation preflight. Accounts checks the recipient,
token, expiry, acceptance and account eligibility. A token valid at
preflight can still change state before an in-flight email reaches its recipient;
expired/reissued links remain invalid in Iris.

`POST /api/invitations/accept/` is public to anonymous callers and all signed-in
roles with a valid token. It accepts only `token` and `password`, returning
HTTP 200 with `{"accepted": true}`. Errors use `{code, message, fields}`:
HTTP 400 for `invitation_invalid`, `invitation_expired`, `invitation_used`,
`email_already_registered` or `validation_error`. Acceptance uses the saved
expiry rather than re-reading lifetime configuration. Signed-in requests still
require CSRF
protection (403 when refused); unsupported methods return 405. A failed request
does not create a user or consume the invitation.

Recognized invitation and password-validation codes map to approved French and
English messages. Unknown validation details receive generic feedback rather
than exception text. Password validation still uses the configured sign-up rules.

## Local setup after pulling

Apply the invitation migration and seed the invitation rules before issuing
invitations. These commands preserve existing development data:

```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_rules
```

## Architectural rules

Other modules must communicate through public services or queries.
Do not import another module's models or internal domain code.

## Accepting an invitation in the browser

The public page `/invitation/:token` (#431) asks for a password and matching
confirmation in French or English. It sends the token and password to the
acceptance API; confirmation stays in the browser. Password inputs are not
trimmed. The backend applies the complete password policy and token checks.

Successful anonymous acceptance opens `/sign-in`. A visitor who already has a
session sees confirmation and guidance to use the existing sign-out control
before signing into the new account. Acceptance never signs in or signs out
automatically. Recoverable errors preserve the entered values for retry;
expired links explain that the inviter must provide a new link.
Unexpected page failures emit only the fixed
`invitation_accept_failed_unexpectedly` event; handled API errors are not logged
again by the page.

## Later workflows

US-57 supplies shared bilingual email templates and queued delivery. The account
adapter maps allauth confirmation and password-reset messages to that service,
using the saved user language and a reviewed action URL. Unsupported allauth mail
types are skipped with the static INFO event `authentication_email_skipped` and
return normally before recipient/context access. They neither queue a message
nor fall back to the superclass or SMTP transport, and they do not turn a normal
account request into a server error. No recipient, prefix or context is logged.
For supported prefixes, missing, non-string or otherwise invalid action URLs are
handled by the shared notification service: EmailLog records
`email_configuration_invalid` with zero attempts and no job. The adapter does not
raise an early URL-type error. Valid supported flows retain their URL/token
ownership and captured language.
US-03 configures the password-reset frontend action URLs and US-02 the
confirmation URL (`/verify-email/{key}`). The `account_already_exists` mail
allauth sends when someone signs up with a registered email is queued as
`account_exists`, with the password-reset link (US-02, below).

US-13 partner approval and operator reissue now build and queue manager
invitations through the shared service. US-06 uses the same service for staff
and manager invitations from the manager's own team. US-05 covers admin staff
invitations. Walk-in household invitations are issued by households (US-18)
and linked on acceptance (US-93). Their callers
build `/invitation/<token>` links from the token returned by
`create_invitation` and `PUBLIC_APP_ORIGIN`, then use
[the notification service](../notifications/README.md). Acceptance does not issue
or send a fresh invitation.

The [store team API](../../../docs/03-design/api.md#own-store-team-us-06)
scopes the roster and writes to the active manager's assigned store. Managers
can resend or cancel pending invitations issued through their team workflow.
The database reserves one pending invitation per store and case-insensitive
email. Notifications supplies delivery state from the invitation's saved
delivery UUID. Issuance and cancellation audit the invitation ID and role.
Removal deactivates a same-store staff account and retains its role and store
link. Successful removal emits `store_team_member_removed` after commit.

## Audit events

Authentication logs `sign_in_succeeded` and `signed_out` with only the user UUID
as account data, for both browser and admin sessions. Anonymous sign-out emits
no account event. `sign_in_failed` and `sign_in_rate_limited` have no account
identifiers. Invitation services emit `invitation_created` and
`invitation_accepted` only after transaction commit, without recipient details,
account identifiers, tokens or passwords. Document later business audit events
when their workflows are added.

## Forgotten password (US-03)

The public `/forgot-password` and `/reset-password/:key` pages support French
and English. Sign-in links to the request page. The request always confirms
that a link will be sent if an eligible account exists. Unknown and inactive
addresses receive the same HTTP 200 body and do not queue email.

Allauth's browser `POST /api/auth/browser/v1/auth/password/request` accepts
`{email}`. Its reset endpoint accepts `{key, password}`; a valid emailed key
authorizes only that account, independently of the visitor's role or session.
Both operations require CSRF and retain allauth's native IP/email limits.
Reset requests are limited to 20 per minute per IP and five per hour per
case-insensitive email address, including unknown addresses.
The browser removes the key from the address with history replacement and keeps
it in memory only; after reloading the clean URL, reopen the email link or request
a new one.
App-client authentication remains disabled. Recovery never signs the visitor in
or switches accounts. A reset of the current account invalidates its existing
session on its next request; the page refreshes the current-user state.

`PASSWORD_RESET_TIMEOUT` is 3600 seconds, the fixed US-03 security requirement.
Django accepts the key at exactly 3600 seconds and rejects it after that instant.
The configured `PUBLIC_APP_ORIGIN` determines the link, never the request host.
The shared notification adapter queues the saved account language after commit
(BR-NOTIF-002 / BR-NOTIF-003). Delivery failures retain their existing safe
EmailLog outcome; failure to write email metadata is caught with a static event
so account membership is not exposed. Passwords/keys are never written to logs.

`SingleUseResetPasswordView` retains allauth's validation, hashing, response,
CSRF and throttling. Its POST locks the target account and revalidates the key
before changing the password. Concurrent reuse yields exactly one successful
reset. Changing to the same password still invalidates the old key through its
new salted hash. Accounts deactivated after issuance cannot reset.

Tests in `tests/password_reset/` trace #427 and #752: actual queued email to
fake transport, request/reset to PostgreSQL, time boundary, replay/concurrent
replay, every role, token ownership, native limits, CSRF, password policy,
invalid payloads, trusted origin, and private queue/database failures.
Frontend tests next to the helpers and public pages cover both languages,
accessible labels/focus, retry and the real headless response contract.

## Online sign-up (US-02)

Anonymous visitors sign up through allauth's browser
`POST /api/auth/browser/v1/auth/signup` with `email`, `password`,
`preferred_language` (`fr` or `en`, default `fr`) and `accept_terms` (must be
true, otherwise `terms_required`). `forms.SignupForm` adds the last two fields,
re-checks the password against the email (allauth's headless signup validates it
without the user, so `password_too_similar` would otherwise never apply), saves the
language and `terms_accepted_at`, and logs `signup_completed` with the user ID after
commit. Any other field (`role`, `store`, `household`) is ignored: the account is an
active beneficiary with no store and no household. Signed-in sessions get 409,
missing CSRF 403, and allauth limits sign-ups to 20 per minute per IP.

`ACCOUNT_EMAIL_VERIFICATION = "mandatory"`: an account signs in only once its email
has a verified allauth `EmailAddress`. Sign-up answers HTTP 401 with a pending
`verify_email` flow and queues the `account_confirmation` email in the chosen
language with a link to `{PUBLIC_APP_ORIGIN}/verify-email/{key}`, valid 24 hours
(`ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 1`, a fixed security setting like
US-03's reset lifetime). An email that already has an account (active, deactivated
or unconfirmed) gets the same answer and no account is created
(`ACCOUNT_PREVENT_ENUMERATION`). `SignupForm.clean` still hashes the password, so the
answer takes as long as a real sign-up and its timing reveals nothing. The address's owner gets the `account_exists` email
instead, in the account's saved language, with a link to reset the password (at most one every 3 minutes). Signing in before confirming answers the same
pending flow and sends a new link, at most one every 3 minutes per address.

Trust is opt-in. `UserManager.create_user` (invitations, `createsuperuser`, test
factories), `seed` and `create_dev_admin` call `UserManager.trust_email`, which gives
the account a verified `EmailAddress`. Any other new account, including every online
sign-up (allauth never calls `create_user`), starts unconfirmed and must confirm its
email. Migration `0007_confirm_existing_emails` confirmed the sign-in address of
every account that existed before; its reverse keeps the rows. Only one account may
hold an email verified, so another account that had verified that address as an
extra one keeps its row unverified and still signs in with its own email.
`create_user` saves the account and its address together: if trusting fails, no
account is left behind.

An account counts as confirmed only when its sign-in address is verified, the same
when an invitation is issued or sent and a household is linked (`account_for_email`)
as when an invitation replaces the account (`email_confirmed_for_update`): a verified
extra address does not count.

Tests in `tests/signup/` and `tests/test_trusted_emails.py` trace #426 and #760.

## Creating an account in the browser

The public page `/sign-up` (Figma R02, adapted) asks for an email, a password and
its confirmation (at least 10 characters, the invitation page's help text), the
language for our emails (following the page's language until the visitor picks
one) and the terms, which open in a new tab so the form is kept. The email is
trimmed. The password is sent as typed; allauth's signup input drops spaces around
it, as its sign-in and reset inputs do, so the client's 10-character check counts
it without them. Client checks only give quick feedback; the backend applies the
password policy. Refusals the visitor fixes (`invalid` email, password
policy codes, `terms_required`) show on their field, the others in a focused notice.
A pending `verify_email` answer shows "Confirm your email" with the address and the
way to get a new link. The same answer covers an email that already has an account,
so the page also tells that person to sign in or reset the password, with a link to
`/forgot-password`. "Use a different email" returns to the form with the email kept
and the passwords cleared.

`/verify-email/:key` keeps the key in memory and replaces the address with
`/verify-email`, like the reset page. It confirms only on "Confirmer mon courriel":
HTTP 200 reloads the profile and opens the role's home, HTTP 401 says the email is
confirmed and links to sign-in, HTTP 400 explains an invalid, expired or used link
and how to get a new one. Sign-in shows `auth.login.emailUnconfirmed` for an
unconfirmed account. Requests are in `frontend/src/features/accounts/signup.ts`;
unexpected answers log only `signup_failed_unexpectedly` or
`email_confirmation_failed_unexpectedly`. If the profile cannot be reloaded after an
HTTP 200, the page logs `email_confirmation_profile_unavailable` (a warning) and
still says the email is confirmed.
