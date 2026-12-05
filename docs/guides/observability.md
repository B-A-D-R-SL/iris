<!-- AI contribution: 50% or more AI-generated -->
# Observability: structured logging and request IDs

This is a reference implementation for epic #373. Backend logs are JSON lines emitted to standard error. Each HTTP response includes a **server-generated** `X-Request-ID` (32 hexadecimal characters), and the same value appears on Iris request log events.

## Privacy

The JSON formatter deliberately **discards arbitrary log message text, exception messages and tracebacks**. Its allowed keys are `timestamp`, `level`, `logger`, `event`, `request_id`, `method`, `route`, `status_code`, `duration_ms`, `exc_type` and `reason`. The mail adapter failure event also permits a validated numeric `smtp_code`. `route` is the matched Django *route pattern*, not a URL containing resource IDs. Requests that do not match a route use `unmatched`.

The `iris.auth` events `sign_in_succeeded`, `signed_out`, `signup_completed` and
`email_confirmed` (US-02) also allow `user_id`,
validated as a UUID. This is the only account identifier allowed in logs;
failed sign-ins and lockouts do not identify the account.

The `iris.validation` INFO event `contact_normalization_rejected` allows only a
`field` name from `phone`, `contact_phone` or `postal_code`. This metadata is
accepted only for that logger and event. No contact value, model identifier or
exception is logged. Invalid input remains unchanged so model validation can
collect all field errors; blank and excluded fields emit no rejection event.

Unsupported allauth mail prefixes produce the static INFO event
`authentication_email_skipped` on `iris.auth`. This event includes no recipient,
template prefix, context, token or exception information; the adapter returns
normally without a queue or transport call.

The `iris.eligibility` event `eligibility_decided` also allows exactly four
business fields: `decision_id` and `household_id` (validated UUIDs), `outcome`
(`eligible` or `ineligible`), and `rule_version` (the positive integer version
of the `lico_thresholds` rule). These fields are allowed only for that logger
and event. No names, income amounts, thresholds, evidence, or staff identifiers
are included. One event is emitted after the surrounding transaction commits;
failed saves and rolled-back workflows emit no success event. This application
log does not replace the append-only audit record tracked in FIX-08 (#634).

Application log events must use static event names, never personal information. **Do not log** bodies, query strings, raw URL paths, cookie or authorization headers, names, email addresses, document data, or other account identifiers. Do not pass such values into event labels. Third-party diagnostic output and Django debug exception pages are outside this formatter's control; production must run with `DEBUG=False`, and logging must be reviewed before handling real beneficiary data.

US-57 notification events use the static names `email_sent`,
`email_retry_scheduled`, `email_send_failed`, `email_queue_failed`,
`email_configuration_failed`, `email_outcome_unavailable` and
`email_cleanup_failed`, plus `email_invitation_unavailable` for stale invitation
preflight. No recipient, message
content, rendering context, one-use link or provider message is attached. The
separate `iris.mailer` transport failure event permits only the exception class,
a registered reason and a validated numeric SMTP response code.
Worker exceptions contain bounded internal error codes with the provider
exception chain suppressed. SMTP/Azure calls stay behind adapters; HTTP diagnostic
logging must not expose provider request bodies or credentials.

`EmailLog` is a protected database delivery record, separate from application
stdout logs. It retains recipient, optional user, template key, language, status,
attempts, a bounded error code and timestamps. It excludes subjects, bodies,
rendering context and tokens. `sent` means transport/provider acceptance, not
inbox receipt. Temporary one-use links belong only in the restricted queue
payload needed for asynchronous delivery. The bounded US-13 partner rejection
reason and producer-validated US-32 suspension/reactivation reasons are likewise
restricted to their temporary payload/email and are absent from EmailLog and
stdout; other template families do not accept reasons or case notes.
An hourly cleanup removes terminal
email jobs after the active retention threshold (24 hours by default), normally
within 24–25 hours with a healthy worker; pending/retrying jobs remain. Legacy
jobs on the default queue require the targeted rollout cleanup described in the
[module runbook](../../backend/modules/notifications/README.md#one-use-links-and-cleanup).

HTTP results: `INFO` for 2xx/3xx and the expected signed-out browser session check, `WARNING` for other 4xx, and `ERROR` for 5xx. The default Django log handler also emits only the allowlisted JSON fields.

Inspect logs locally with `docker compose logs -f backend`. Trace an HTTP response by matching its `X-Request-ID` to a JSON log event. For example:

```json
{"timestamp":"2026-10-10T20:00:00.000+00:00","level":"INFO","logger":"iris.http","event":"http_request","request_id":"0123456789abcdef0123456789abcdef","method":"GET","route":"api/health/","status_code":200,"duration_ms":2}
```

The frontend has one logger at `frontend/src/shared/logger.ts`. It emits structured `INFO`, `WARNING` and `ERROR` events with a limited set of fixed event names. It never includes user-supplied values.


## Failure diagnostics

`exc_type` is the exception class name only. Pass the class object in `extra`
(for example, `{"exc_type": type(exc)}`), not its message, instance or a string.
The formatter also extracts the class from standard `exc_info` records. It
never serializes the exception value, traceback, chained causes or message.
Django-caught view exceptions are emitted as `http_request_failed` through
`django.request`; exceptions reaching `RequestIdMiddleware` emit that event
through `iris.http` and are re-raised. The request ID correlates the failure
with the request's completion event. Both paths use
`reason="unhandled_exception"` when the Django record has no explicit reason.

`reason` accepts these registered codes only:

| Code | Meaning |
| --- | --- |
| `unhandled_exception` | An exception escaped the request handler |
| `smtp_error` | The SMTP transport rejected or failed delivery |
| `connection_error` | Connection, DNS, timeout or TLS failure during delivery |
| `transport_error` | An unexpected provider failure sanitized by the mail adapter |

Unknown codes and free text are dropped. Register additional static codes in
`iris.observability._REASON_CODES` with tests and documentation when a service
needs them; never derive a code from user input or an exception message.

`SmtpMailer.send` logs `email_send_failed` at ERROR with `exc_type` and a
registered `reason`. Only this event on `iris.mailer` may include `smtp_code`,
a strict integer from 400 through 599; booleans, strings, provider text and
out-of-range values are discarded. For example, `SMTPDataError(451, ...)` logs
451 and remains retryable, while a 554 response logs 554 and is permanent.
Recipient-specific refusal maps are never logged as they contain addresses.

The adapter uses the shared `MailerError` contract from US-57: SMTP response or
recipient rejections raise `provider_rejected` with the existing transient/
permanent retry classification; network and other provider failures raise
`transport_unavailable`. Provider exception chains are suppressed with
`raise ... from None`, keeping queue exception handling free of addresses,
subjects, bodies and provider text. Explicit pre-send input validation remains
`ValueError`; worker retry policy and safe error codes remain unchanged.

Only `GET /api/auth/browser/v1/auth/session` returning 401 is an expected
signed-out session check. Its Iris, Django request and development-server
records use INFO. Query strings are never logged. DELETE/sign-out requests,
other paths and other 4xx responses keep WARNING; 5xx responses keep ERROR.
`ExpectedSessionCheckFilter` is configured on `django.request` and
`django.server` in `iris/settings/base.py` to avoid duplicate warnings.


## Walk-in decision events (US-18)

`iris.households` emits `walk_in_decision` at INFO after the approval
transaction commits. The formatter keeps `household_id` (a validated UUID),
`outcome` (`approved`, `rejected` or `review_required`) and `reason_codes`, a
comma-separated list written only when every code is a registered review or
rejection code (for example `NAME_MISMATCH` or `INCOME_ABOVE_LICO`); an approval
has no codes. `walk_in_invitation_skipped` keeps `household_id` and the reason
`email_already_registered`. These fields are allowed only for these events;
names, incomes, emails and staff identifiers are never written. A rolled-back
approval emits no event.

US-93 adds two events with `household_id` only, both after commit:
`walk_in_account_linked` when a walk-in file gets its holder account (by
accepting the invitation or at the counter; the audit event's `method` says
which) and `walk_in_invitation_resent` when staff send a new set-password link.
The account, its email and the token are never logged.

## Listing posting events (FIX-01)

`iris.listings` emits `listing_published` at INFO after transaction commit,
with `listing_id` and `store_id` validated as UUIDs. These fields are allowed
only for this logger/event. Rollbacks emit no publication event.

`listing_post_refused` uses WARNING and one registered `reason` per distinct
validation code. Early POST permission refusals use `store_access_denied`;
malformed JSON and unsupported request media use `listing_validation_failed`.
The API preserves service events without adding a duplicate generic event;
GET failures do not count as posting attempts.
Codes are `title_length`, `description_length`,
`quantity_range`, `unit_choice`, `household_range`, `value_range`,
`confirmation_required`, `timezone_required`, `pickup_start_range`,
`pickup_duration`, `unsafe_listing`, `category_prohibited`,
`best_before_required`, `best_before_too_early`, `category_inactive`,
`photo_type`, `photo_size`, `photo_invalid`, `listing_validation_failed`,
and `store_access_denied`. Unrecognized model validation codes use
`listing_validation_failed`, never free text.

`listing_posting_unavailable` uses ERROR with `listing_rules_missing`,
`posting_rules_invalid`, `safety_rules_invalid`, `safety_checker_missing`,
`safety_contract_invalid`, `photo_store_unconfigured` or `photo_store_failed`.
The categories form endpoint follows the same unavailable policy. Every 503
uses the translated generic posting-unavailable message.

`listing_photo_store_failed` records ERROR and `exc_type=type(exc)` only;
provider messages and tracebacks are excluded. The existing
`listing_photo_cleanup_failed` event retains its opaque `photo_ref`.
No event includes a title, description, name or uploaded filename.
