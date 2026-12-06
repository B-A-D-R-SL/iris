<!-- AI contribution: 50% or more AI-generated -->

# US-58 pickup window reminder

Sources: [US-58 #542](https://github.com/B-A-D-R-SL/iris/issues/542) and
[T-08.58.1 #766](https://github.com/B-A-D-R-SL/iris/issues/766).

Send the existing bilingual `pickup_window_open` email to the household's saved
contact when its reserved reservation's pickup window opens. Use the existing
notification service, fake mailer, captured language and RuleSet retry policy.

## Approaches

A job scheduled when reserving would target the exact start but would need
backfilling existing reservations and rescheduling edited windows. A recurring
scan also covers existing reservations and worker downtime. The implementation
choice is a scan every minute, using the current database window and worker time.
Healthy workers queue a reminder at the first scan on or after pickup starts,
normally within one minute; worker availability and queue latency affect delivery.

## Behavior and constraints

- Only `reserved` reservations on published listings qualify, including sold-out
  listings. The pickup start and end are inclusive, matching pickup confirmation.
- Never queue before the start or after the end. Catch up while the window is open.
- Lock and recheck each reservation. Save `pickup_reminder_queued_at` in the same
  transaction as its EmailLog to prevent repeated/overlapping scans duplicating it.
- A missing household email is skipped; malformed/configuration failures remain
  visible in EmailLog. Existing BR-NOTIF-002 commit/enqueue/provider limitations
  apply: the timestamp means recorded for queueing, not delivered. Failed email
  issuance is not automatically reissued by each scan.
- Use public listing/household interfaces. No direct cross-module model imports,
  new endpoint, frontend decision, private content or external provider in tests.
- Add a reversible nullable timestamp migration; no existing data is deleted.
- Use a dedicated `pickup-reminders` queue. Apply the existing notification
  retention RuleSet in hourly cleanup to bound terminal scans and their events.

## Verification

Test exact start, just before/after, end boundary, every reservation status,
unpublished listings, repeat/overlapping scans, missing/invalid contacts,
transaction rollback, queue/provider failure, current execution time, and French
and English delivery. Follow an API-created reservation through the database,
real queue and worker body to the fake mailer. Run backend checks and coverage;
the changed code must exceed 70%. No domain code changes are required.
