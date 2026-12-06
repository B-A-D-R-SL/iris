<!-- AI contribution: 50% or more AI-generated -->

# Pickup Window Reminder Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans and test-driven development.

**Goal:** Complete US-58 (#542) and its unit-test sub-issue (#766).

**Architecture:** A minute periodic task invokes the reservations public service.
The service finds open pickup windows via listing queries, locks reservations,
records a reminder timestamp and calls the existing notification service.

**Tech Stack:** Django, PostgreSQL, Procrastinate, pytest, fake mailer.

**Spec:** `docs/superpowers/specs/2026-12-05-pickup-window-reminder-design.md`.

## Global Constraints

Follow `.coderabbit.yaml` and `docs/05-process/review-rules.md`. Declare AI usage
in changed source headers. No AI usage entries in this repository. Leave commit
and push to the developer. Use the existing checkout on the requested new branch.

## Review Focus

- Old periodic timestamps must not cause stale reminders after downtime.
- Sold-out listings must still notify the households that reserved their stock.
- Repeat and overlapping scans must not create duplicate messages.
- Queue/provider failures must retain safe, observable delivery outcomes.
- Rollback and missing contacts must not leave phantom reminders.

## Task 1: Reminder selection and durable issuance

Files: reservation model/migration, `listings/queries.py`,
`reservations/services.py`, and `reservations/tests/test_pickup_reminders.py`.

- [x] Write behavior tests and observe failure before implementation.
- [x] Add the nullable timestamp and public listing-window query.
- [x] Implement `queue_pickup_reminders(*, now=None) -> int`, with row locks,
  status/window rechecks and transaction-aware notification issuance.
- [x] Pass boundary, status, idempotency, rollback and contact tests.

## Task 2: Worker entry point and integration verification

Files: `reservations/tasks.py`, reminder worker/API tests, `backend/pyproject.toml`
for narrow test-only boundary exceptions, business rules and module README.

- [x] Test real API reservation creation through reminder issuance and delivery.
- [x] Add minute periodic registration; sanitize and log unexpected task errors.
- [x] Bound terminal scan retention through shared cleanup on a dedicated queue.
- [x] Test stale periodic timestamps, concurrent scans, queue/provider failure,
  bilingual delivery and application log privacy.
- [x] Run full backend tests with coverage and lint/format/type/import/dead-code/
  migration checks. Review the complete diff and provide commit/push commands.

## Review and verification record

The notification/reservation API baseline passed 484 tests. The initial service
test failed because the service was missing, and the periodic-worker test failed
because the task was unregistered. Both passed after implementation. The final
focused Linux run passed 32 reminder/cleanup cases.

Independent review found unbounded completed scan jobs; a new retention case
failed before extending shared cleanup and passed afterward. It also found a
misleading queue-success event and a broken Markdown table; both were corrected.
The source event is now `pickup_reminder_recorded`, including failed issuance.

The full-suite run exposed a concurrency-test isolation error: unmanaged
Procrastinate jobs survive Django's transaction-test flush, so counting every
job also counted earlier tests' retained jobs. Running cleanup before the
concurrency case reproduced seven jobs instead of one. Restricting the assertion
to this reminder's EmailLog lock passed all four cases in that ordering. No
application change was needed for this test correction.

Linux Ruff lint/format, mypy (524 sources), all four import contracts and vulture
passed. An isolated migration database reported no drift and successfully
reversed/reapplied reservation migration 0003. The ordinary local database has
pre-existing inconsistent migration history, so it was not modified.

The final full CI-selection run (`pytest -m "not slow_expiry" --cov`) completed
with **4,081 passed, five skipped, one deselected and two failures**, and
**96.91% total coverage**. All 32 reminder/cleanup cases passed in that run.
Comparison of the working diff with coverage's executable statements found
**39/39 changed application statements covered (100%)**; no domain code changed.

The deployment-check failure was test-environment setup: the isolated test URL
named a non-existent base database, while pytest created only its `test_` database.
The exact deployment test passed against the normal configured database, both in
the checkout and temporary copy. The second failure was
`modules/households/tests/test_search_load.py::test_api_p95_under_500ms_at_100_requests_per_second`
(1,532.39 ms p95 versus a 500 ms budget). Running that exact test with coverage
against a clean `git archive HEAD` snapshot of unchanged main also failed. This
pre-existing load benchmark remains a full-suite limitation; no household search
code was changed. No green CI or live CodeRabbit approval is claimed.

Changes remain uncommitted on `US-58-pickup-window-reminder`; the developer owns
commit, push, PR creation, wiki usage recording and teammate review.
