<!-- AI contribution: 50% or more AI-generated -->
# Reservations module

**Owner pair:** Goods
**Status:** Reservation table added for the SET-18 seed. The browse endpoint (US-36), reserving (US-41) with its confirmation email (US-42), pickup lookup/confirmation (US-44), the pickup history (US-48) and cancelling (US-43) are implemented.

## Responsibility

Own the reservations feature boundary within the Iris modular monolith.

## Layers

- `api/`: HTTP validation, permissions, and routing
- `domain/`: Pure Python business rules; no Django dependencies
- `services.py`: Public write operations and transactions
- `queries.py`: Public read-only operations
- `models.py`: Module-owned Django models
- `tests/`: Domain, service, and API tests

## Public functions

`Reservation` stores the columns from the database design. The SET-18 seed
inserts fictional reservations; US-41 added `created_at`, `updated_at` and the
indexes `(household, status)` and `(status, listing)`.

- `services.reserve(user, household_id, listing_id, quantity, now=None)`
  (US-41): reserve units for an approved household in one transaction. It
  locks the household (`households.services.lock_approved_household`), checks
  the limits (`domain/limits.py`), takes the units
  (`listings.services.take_units`, one conditional UPDATE) and saves the
  reservation with a new 6-character code (`domain/codes.py`), drawing again
  on a clash. Raises `services.ReservationRefused(code)` with nothing changed.
  Rules BR-RES-006 to BR-RES-010 in `docs/02-requirements/business-rules.md`.
  It also queues the `reservation_confirmed` email (US-42) to the account that
  reserved, built by `domain/confirmation.py`: what was reserved, the store's
  name and address, the pickup window and the code, no personal details. It is
  sent only if the reservation commits.
- `queries.lookup_pickup(staff, code, now=...)`: the reservation a typed or
  scanned code names at the staff member's store, as a `Pickup` (first name and
  last initial only). Raises `domain.pickup.PickupRefused` with a code such as
  `wrong_store` or `already_picked_up` (US-44).
- `services.confirm_pickup(reservation_id, staff, now=None)`: mark it picked up
  with who and when, once, under a row lock (US-44).
- `services.queue_pickup_reminders(now=None)` (US-58): issue one bilingual
  `pickup_window_open` email per household/listing pickup window with reserved
  reservations. Returns the number of messages recorded for queueing. Uses the
  household's saved email/language and filters missing contacts before locking.
  Each email names the store, item and Montreal closing date/time. No new endpoint.
- `cancellation_services.cancel_reservation(reservation_id, household_id, now=None)`
  (US-43): cancel the household's own reservation and give its units back in one
  transaction. It locks the listing, then the reservation; `domain/cancellation.py`
  decides whether it is late or too late. Raises `CancellationRefused(code)` with
  nothing changed. Rules BR-RES-015 and BR-RES-016.
- `services.cancel_open_for_household(household_id)`: cancel reserved claims for
  a household without a late-cancellation strike (must run in a transaction).
- `services.cancel_for_cancelled_listings(listing_ids, store_name=)` (US-14):
  mark reserved claims on those listings `cancelled_by_store` with no strike and
  queue one `reservation_cancelled_by_store` email per claim (households without
  an email are skipped). Must run in the deactivation transaction (BR-STORE-003).
- `queries.household_count_for_listings(listing_ids)`: households with an email
  holding a reserved claim on those listings, counted once each: who the
  deactivation would email, for its preview (US-14).
- `permissions.pickup_store_id(user)`: the store whose pickups the user may
  confirm; raises `PermissionDenied` for everyone else.
- `queries.household_history(household_id, now=, as_of=None, status=None)`
  (US-48): the household's reservations as rows, upcoming ones first (soonest
  first), then the rest (latest pickup window first), ordered down to the ID.
  The order uses `as_of` (page 1's time, carried in the `next` link), so a
  window ending between pages never repeats or skips a row; `upcoming` uses
  `now`. `queries.upcoming_count(rows)` counts the upcoming rows across every
  page, for the page's `upcoming_count`. `queries.history_entries(rows)` adds the listing and store of
  one page and keeps the pickup code only while upcoming. Rules BR-RES-011 and
  BR-RES-012.

Pickup endpoints (store staff and managers): `POST /api/store/pickups/lookup/`
and `POST /api/store/pickups/{id}/confirm/`, in `api/store_urls.py`. Rules
BR-RES-001 to BR-RES-005 are in `docs/02-requirements/business-rules.md`.
Confirming does not change listing stock.

## Endpoints

- `GET /api/listings/?category=&store=&today=` (US-36): the listings the
  signed-in household can see, always 20 a page (`?page=`; `page_size` is
  ignored, as #506 asks), sorted by pickup start. Signed out gets 401. Any role other than an active
  `beneficiary` gets 403 (`permission_denied`), and so does a household that is
  not approved or has expired (`household_not_approved`). Invalid filters get
  400.
- `POST /api/reservations/` (US-41, `api/reserve_views.py`): reserve for the
  signed-in household; 201 with the pickup code. Refusals and their statuses
  are listed in `docs/03-design/api.md`.
- `GET /api/reservations/me/?status=` (US-48, `api/history_views.py`): the
  pickup history of the household the signed-in beneficiary holds, whatever
  its status, 20 a page; the `next` link carries `as_of`. Signed out gets 401,
  other roles 403, an unknown status or a bad `as_of` 400. No household, or an
  anonymized one, gets an empty list.
- `POST /api/reservations/{id}/cancel/` (US-43, `api/cancel_views.py`): cancel a
  reservation of the household the signed-in beneficiary holds, whatever the
  file's status; 200 with `late_cancel`. Refusals are in `docs/03-design/api.md`.

The view is here, not in `listings/api/`, because reservations is the module
allowed to read both `households.queries` (is the household approved?) and
`listings.queries` (what can it see?), as `[tool.importlinter]` in
`pyproject.toml` and the module diagram in `docs/04-architecture` show. The
view only checks permission, validates the filters, calls those two queries and
pages the result. Visibility itself is decided in
`listings.queries.visible_listings`.

## Architectural rules

Other modules must communicate through public services or queries.
Do not import another module's models or internal domain code.

## Pickup reminder worker (US-58)

The existing Procrastinate worker autodiscovers `tasks.send_pickup_reminders`.
It runs every minute on `pickup-reminders`, using execution time rather than the
periodic job's timestamp. Healthy workers normally queue reminders within one
minute of pickup opening; queue/provider latency affects actual delivery. A
restart catches up only on windows still open. Both window boundaries count,
including sold-out published listings, as their reserved households still need
the reminder. Current listing windows are read each scan, so edits need no
rescheduling. Cancelled/picked-up/no-show reservations are skipped.

Locks follow household → listing → reservation, matching cancellation workflows
and the parent locks required by receipt foreign keys. Busy households are skipped
for a later scan. Each candidate reservation is checked again. `PickupReminder` has a
database unique constraint on household, listing, pickup start and pickup end.
The receipt, EmailLog and reservation's `pickup_reminder_queued_at` commit together.
Reservations sharing a window receive one email; later reservations in an already
recorded window are marked covered without sending again. Overlapping scans skip
locked reservation rows and the database serializes competing window receipts. This
does not promise exactly-once provider delivery: the existing BR-NOTIF-002
commit/enqueue gap applies. Malformed contacts, missing configuration and queue
failures remain visible in EmailLog; terminal failures require operator
investigation, rather than automatic reissue every minute. Temporary provider
failures use the captured notifications RuleSet delays. Files without an email
are excluded in the candidate query, avoiding per-minute row locks; a contact
added while the window remains open can qualify on the next scan. Migration 0004
backfills receipts from existing issuance timestamps, with no email sent during
migration. Reversal removes the new receipt table and retains reservation rows
and their timestamps; it does not resend notifications.

Reservations' own hourly `tasks.cleanup_pickup_reminder_jobs` applies
`notifications.job_retention_hours` to terminal scan/cleanup jobs in
`pickup-reminders`. Email cleanup remains independent, so an email-queue outage
cannot prevent reminder cleanup. Failures have a dedicated safe log event and
the registered queue name. Active jobs, receipts and delivery metadata remain intact.

`tests/test_pickup_reminders.py` covers boundaries, statuses, repeat/concurrent
scans, rollback, contacts, bilingual delivery, API-to-database-to-email
integration, stale worker timestamps and safe queue/provider/database failures.
The companion `test_pickup_reminder_groups.py`, `test_pickup_reminder_cleanup.py`
and `test_pickup_reminder_migration.py` cover grouping/database uniqueness, early
contact filtering, independent retention and upgrade/backfill behavior.

## Future implementation

Browse (US-36), reserving (US-41), pickup lookup and confirmation (US-44)
the pickup history (US-48) and cancelling (US-43) are implemented above. Strikes
(US-54) and late confirmation (US-45) are still open.

## Audit events

No audit events yet: `AuditEvent` only has the actions `view` and
`decision`. The reservation row keeps who made it and when (`made_by`,
`made_by_type`, `created_at`) and who confirmed the pickup and when
(`confirmed_by`, `picked_up_at`). A reservation logs `reservation_created` and
a confirmed pickup logs `pickup_confirmed` and a cancellation
`reservation_cancelled` after the commit, with no names or codes.
