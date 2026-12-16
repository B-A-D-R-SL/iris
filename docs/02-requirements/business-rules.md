<!-- AI contribution: 50% or more AI-generated -->
# Business rules

Every rule Iris applies, with its default value. Values marked *(setting)* are stored as versioned rule sets in the rule settings module (`rules`, model `RuleSetVersion`); publishing a new value creates a new version, so past decisions stay reproducible. Business-rule functions in `domain/` receive these values as arguments. Some fixed limits are not settings, for example the 500-character decision reasons (BR-PARTNER-04, BR-STORE-005) and the 6-character pickup code (BR-RES-010).

**Who can change a setting today:** only a developer or operator. Release 1 has no rules API, no settings screen and no Django admin page for rules. Values are loaded by the `seed_rules` management command (`backend/modules/rules/management/commands/seed_rules.py`) and changed by calling `rules.services.publish()`. An admin settings screen is planned in [US-69 #560](https://github.com/B-A-D-R-SL/iris/issues/560).

Decisions taken where B.A.D.R. had not specified anything are marked **Default**. They can be changed later through a new rule version or an ADR.

Each module owner publishes and updates their rules in this document through reviewed pull requests.

## Permission matrix

Who may do what, taken from the DRF permission classes (the server
decision) and the React route guards (which only shape the interface). Checked
against the Release 1 baseline `main` at `c13fc04` on November 17, 2026;
later additions name their story and release. Every permission also requires
an active account (`is_active`); Django's `is_staff` flag is not used. DRF's
default is `IsAuthenticated` (`backend/iris/settings/base.py`), and
`backend/tests/test_endpoint_access.py` keeps the inventory of every endpoint's
access rule.

Roles: **A** admin, **IW** intake worker, **SM** store manager, **SS** store staff,
**B** beneficiary (household account), **Anon** not signed in. "Yes" means the
server allows it; "–" means it refuses it.

| Capability | API (permission class) | A | IW | SM | SS | B | Anon | React route and guard |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Apply to become a partner | `POST /api/partner-applications/` (`AllowAny`, 5/hour/IP) | Yes | Yes | Yes | Yes | Yes | Yes | `/partner/apply`, public |
| Accept an invitation | `POST /api/invitations/accept/` (`AllowAny`) | Yes | Yes | Yes | Yes | Yes | Yes | `/invitation/:token`, public |
| Create a household account | `POST /api/auth/browser/v1/auth/signup` (allauth; signed-in sessions get 409; 20/min/IP) | – | – | – | – | – | Yes | `/sign-up`, public (US-02) |
| Confirm an email | `POST /api/auth/browser/v1/auth/email/verify` (allauth; the emailed key confirms only its own account) | Yes | Yes | Yes | Yes | Yes | Yes | `/verify-email/:key`, public (US-02) |
| Read active categories | `GET /api/categories/` (`AllowAny`) | Yes | Yes | Yes | Yes | Yes | Yes | used by public and store forms |
| Read own profile | `GET /api/me/` (default `IsAuthenticated`) | Yes | Yes | Yes | Yes | Yes | – | sign-in and every guard |
| Change own language | `PATCH /api/me/` (default `IsAuthenticated`, own account only) | Yes | Yes | Yes | Yes | Yes | – | language switch in every top bar or account menu (US-08) |
| Search households, open a file | `/api/staff/households/` (`IsIntakeWorkerOrAdmin`, households) | Yes | Yes | – | – | – | – | `/staff/households`, `/staff/households/:id`: `RequireHouseholdSearch` (asks the API) |
| Register a walk-in, record notices, submit, approve | `/api/staff/households/…` (`IsIntakeWorkerOrAdmin`, households) | Yes | Yes | – | – | – | – | `/staff/walk-in…`: `RequireRole` staff (A, IW) |
| Link a household's existing account, resend its invitation | `/api/staff/households/{id}/link-account/`, `…/resend-invitation/` (`IsIntakeWorkerOrAdmin`, households) | Yes | Yes | – | – | – | – | card on `/staff/households/:id` and under the walk-in approval, shown from the API's `account` state |
| Open a notice file | `/api/staff/notices/{id}/file/`, `/api/staff/notice-files/{token}/` (`IsIntakeWorkerOrAdmin`, documents) | Yes | Yes | – | – | – | – | inside the walk-in and household screens |
| Suspend or reactivate a household | `/api/staff/households/{id}/suspend/`, `…/reactivate/` (`IsAdmin`, households) | Yes | – | – | – | – | – | button on `/staff/households/:id`, shown from the API's advertised actions |
| Decide partner applications | `/api/staff/partner-applications/` (`IsActiveAdmin`, stores) | Yes | – | – | – | – | – | `/staff/partners`: `RequireRole` admin |
| Edit, deactivate, reactivate stores | `/api/staff/stores/` (`IsStoreAdmin`, stores) | Yes | – | – | – | – | – | `/staff/stores`, `/staff/stores/:id`: `RequireRole` admin |
| Read and edit own store profile (US-15, Release 2) | `GET/PATCH /api/store/profile/` (`IsStoreManager`, stores) | – | – | Yes | – | – | – | `/store/profile`: `RequireRole` store manager only |
| Manage own store team (US-06, Release 2) | `/api/store/team/` and its member and invitation routes (accounts) | – | – | Yes | – | – | – | `/store/team`: `can_manage_store_team` from `/api/me/` |
| Create and edit categories | `/api/staff/categories/` (`IsActiveAdmin`, categories) | Yes | – | – | – | – | – | `/staff/categories`: `RequireRole` admin |
| Search the audit log | `/api/staff/audit/` (`IsAuditAdmin`) | Yes | – | – | – | – | – | `/staff/audit`: `RequireRole` admin |
| Post a listing (own store only) | `/api/store/listings/`, `/api/store/listings/categories/` (`IsStorePoster`) | – | – | Yes | Yes | – | – | `/store/listings/new`: `RequireRole` store (SM, SS) |
| Look up and confirm a pickup (own store only) | `/api/store/pickups/` (`IsPickupStaff`) | – | – | Yes | Yes | – | – | `/store/confirm`: `RequireRole` store |
| See my file status and expiry | `GET /api/households/me/` (`IsActiveBeneficiary`; the household the account holds) | – | – | – | – | Yes | – | `/home`: `RequireRole` household (B) |
| Browse listings | `GET /api/listings/` (`IsBeneficiary` + linked approved, unexpired household) | – | – | – | – | Yes | – | `/listings`, `/listings/:id`: `RequireRole` household (B) |
| Reserve | `POST /api/reservations/` (`IsBeneficiary` + linked approved, unexpired household) | – | – | – | – | Yes | – | from `/listings/:id` |
| Cancel my reservation | `POST /api/reservations/{id}/cancel/` (`IsBeneficiary`; only a reservation of the household the account holds, any file status) | – | – | – | – | Yes | – | from `/reservations` (US-43) |
| See my reservations and pickup history | `GET /api/reservations/me/` (`IsBeneficiary`; the household the account holds, any file status) | – | – | – | – | Yes | – | `/reservations`: `RequireRole` household (B) |
| Read the API schema and docs | `/api/schema/`, `/api/docs/` (`IsActiveAdmin` in `backend/iris/api.py`, deployed settings only) | Yes | – | – | – | – | – | none |

Notes:

- Store accounts must also have an assigned store; listings and pickups are
  limited to that store (`listings/permissions.py`, `reservations/permissions.py`).
- Manager profile access uses the account's assigned store, including a deactivated
  store. It does not grant posting, pickup or store-status permissions.
- Browse and reserve also need the beneficiary account to be linked to an
  approved, unexpired household (`Household.holder`). A walk-in household gets
  that link when its set-password invitation is accepted, or when staff link an
  existing account at the counter (BR-HH-ACCOUNT-001 to 004, US-93
  [#704](https://github.com/B-A-D-R-SL/iris/issues/704)).
- Sign-in, sign-out, password reset, sign-up and email confirmation are allauth
  routes under `/api/auth/`. Sign-up is open to anonymous visitors only and a new
  account signs in once its email is confirmed (BR-SIGNUP-001 to 004, US-02).
- Sources: the permission classes in `backend/modules/*/api/` (households
  `api/views.py`, documents `api/views.py`, stores `api/staff_views.py` and
  `api/staff_store_views.py` and `api/profile_views.py`, categories `api/staff_views.py`, audit
  `api/views.py`, listings `api/permissions.py`, reservations `api/permissions.py`
  and `api/store_permissions.py`), the role groups in
  `backend/modules/accounts/queries.py`, the route guards in
  `frontend/src/app/routes/*.tsx`, `frontend/src/app/RequireRole.tsx` and
  `frontend/src/app/RequireHouseholdSearch.tsx`, and the menus in
  `frontend/src/app/navigation.ts`.
- Planned, not built: admin invites staff (US-05), today's pickups (US-38),
  reserve on someone's behalf (US-47), rule
  settings screens (US-69), staff two-factor sign-in (US-09).

## Shared household access (US-63)

Mark confirmed this scope for US-63: intake workers and administrators share
household files across staff; the registering staff member does not own the file.

| Rule ID | Business rule |
| --- | --- |
| BR-HH-ACCESS-001 | Active intake workers and administrators can search all non-anonymized households, including files created by another staff member and unassigned files. Other roles, inactive users and anonymous callers are refused. `created_by` records provenance and never restricts staff search scope. |
| BR-HH-ACCESS-002 | Anonymized households are excluded before counting and pagination and cannot be read, edited or offered for resuming through the walk-in endpoints. |
| BR-HH-AUDIT-001 | Search results disclose household details. Persist a view event for each returned household before disclosing the response; an audit failure prevents disclosure. Events contain household IDs and empty metadata, never search text or personal details. |
| SEC-08 | Walk-in creation, reads of the detail, notices list and decision summary, edits, notice recording and submission append central audit events with actor, household ID and action. Each eligibility decision appends an event containing decision ID, eligible/ineligible outcome and LICO rule version. Mutations and audit events share one transaction: either failure rolls back both. Automatic decisions have a null actor and system role. A failed read audit prevents disclosure. |
| SEC-09 | Walk-in audit metadata is empty. Eligibility audit metadata accepts only a canonical decision UUID, a closed eligible/ineligible outcome and a positive integer rule version. Never include names, contact/address details, birth dates, income amounts, thresholds or document contents. |

These access and privacy rules have no configurable numeric threshold. The API
enforces them; the frontend uses the search API's authorization response to decide
whether to open the search screen. Audit retention and any change to disclosure
logging belong to an agreed audit/privacy policy.

## Invitations (US-04)

| Rule ID | Business rule |
| --- | --- |
| BR-INV-001 | Set an invitation's expiry from the active `invitations.expires_after_days` RuleSet, initially **7 days** *(setting)*. The saved expiry is exclusive and later rule versions affect only newly created invitations. Missing or unusable configuration prevents invitation creation. |
| BR-INV-002 | A valid invitation can be accepted once. Create the user and record acceptance atomically; failed validation does not consume the token. Concurrent acceptance cannot create or overwrite multiple accounts. |
| BR-INV-003 | Standard invitations create new active accounts. Refuse an email already registered to any active or inactive account whose sign-in email is confirmed, case-insensitively, both when issuing and when accepting. An online account whose sign-in email nobody confirmed is replaced on acceptance, unless records it holds block its deletion (BR-SIGNUP-005). The invitation supplies the new account's identity, role and optional store. A store-team restoration invitation follows BR-TEAM-002. |

Sources: [US-04 #428](https://github.com/B-A-D-R-SL/iris/issues/428),
[task #430](https://github.com/B-A-D-R-SL/iris/issues/430), and Leon's
new-account-only scope decision recorded on the wiki's
[Iteration 4 – AI Usage](https://github.com/B-A-D-R-SL/iris/wiki/Iteration-4-%E2%80%93-AI-Usage#us-04-accept-an-invitation-and-set-a-password) page.
Tokens contain 32 random bytes; store only their SHA-256 hash. The public
acceptance endpoint sets the password and leaves the browser session unchanged.
Issuing screens and invitation emails belong to the calling workflows.

## Online accounts (US-02)

| Rule ID | Business rule |
| --- | --- |
| BR-SIGNUP-001 | An applicant creates an account online with an email address, a password (at least 10 characters, not a common password, not entirely numeric, not similar to the email), its confirmation, a preferred language (French by default; a visitor who switched the page to English starts on English, and either can be picked) and acceptance of the terms of use and privacy policy. The account is an active beneficiary with no store and no household; the request cannot choose another role, a store or a household. The time the terms were accepted is saved (`terms_accepted_at`). |
| BR-SIGNUP-002 | A new account cannot sign in until its email is confirmed through the emailed link, valid **24 hours** *(security setting, not a RuleSet value)*, so it cannot apply before then. Signing in before confirming sends a new link, at most one every 3 minutes. Confirming in the browser that signed up also signs in; elsewhere it only confirms. |
| BR-SIGNUP-003 | Signing up with an email that already has an account, active, deactivated or unconfirmed, gets the same answer as a new signup, in about the same time, and creates no account, so the form never reveals which emails have accounts. Only the address's owner is told, by an email with a link to reset the password. |
| BR-SIGNUP-004 | Accounts created any other way (invitations, staff and admin tools, seed data) have their email confirmed when they are created; the US-02 migration confirmed every account that existed before. |
| BR-SIGNUP-005 | An online account whose sign-in email nobody confirmed does not hold that email yet (a verified extra address does not confirm it): staff can still send an invitation for it, and accepting the invitation replaces the unconfirmed account, because the invitation link proves the email. If records the unconfirmed account holds block its deletion, acceptance is refused (`email_already_registered`), the account keeps its email and the invitation stays unused. A confirmed account keeps its email. |

Sources: [US-02 #426](https://github.com/B-A-D-R-SL/iris/issues/426) and its
unit-tests task [#760](https://github.com/B-A-D-R-SL/iris/issues/760). Logs name
the user ID only (`signup_completed`, `email_confirmed`).

## Language (US-08)

| Rule ID | Business rule |
| --- | --- |
| BR-LANG-001 | Iris is in French or English, French by default. Every page has the language switch: in the top bar of public and staff pages, in the account menu of household and store pages. A visitor's choice is kept in the browser (`iris:language`), so a reload keeps it. Once a signed-in account loads, its saved language is shown. |
| BR-LANG-002 | Every signed-in role may change its own language with `PATCH /api/me/` (`{"language": "fr" \| "en"}`), and only that field; any other value or field is refused and nothing changes. Anonymous visitors cannot save one. The switch changes the screen at once and saves the choice on the account; quick switches are saved in the order chosen, so the account keeps the last one, and a save names the account that chose it (`X-Account-Id`), so it never changes another account signed in since; if saving fails, the screen keeps the new language and the account the old one. |
| BR-LANG-003 | Emails to an account use its saved language (BR-NOTIF-003). A household file linked to an account follows its holder's language, so the household's emails (status changes, cancelled reservations) use it too: an account created from a walk-in invitation starts in the language staff recorded on the file; a file linked at the counter takes the account's language; a later change on the account changes the file. An anonymized file is not changed. |

Sources: [US-08 #435](https://github.com/B-A-D-R-SL/iris/issues/435) and its
unit-tests task [#751](https://github.com/B-A-D-R-SL/iris/issues/751). The change
is logged as `language_changed` with no user details, only when the language
actually changes.

## Household accounts (US-93)

| Rule ID | Business rule |
| --- | --- |
| BR-HH-ACCOUNT-001 | The set-password invitation sent at walk-in approval names its household and is audited (`invite`), like a resend. Accepting it creates the beneficiary account and makes it the file's holder in the same transaction. A file that already has a holder, or was anonymized, refuses the acceptance and no account is created. |
| BR-HH-ACCOUNT-002 | When an approved walk-in file's email already has an Iris account, an intake worker or admin may link that account only after comparing the person's ID with the holder on the file and the name on the account, and confirming the check. Only an active beneficiary account whose sign-in email is confirmed and that holds no household can be linked; staff and store accounts, deactivated accounts, accounts whose sign-in email nobody confirmed (US-02: anyone can start an online account with any email) and accounts that already hold a household are refused with a message saying why. The link is audited (`link_account`). |
| BR-HH-ACCOUNT-003 | A household has at most one linked account and an account holds at most one household (one-to-one `Household.holder`); a concurrent second link is refused. |
| BR-HH-ACCOUNT-004 | Staff may send a new set-password link to an approved walk-in file that has an email and no linked account, when the email failed or the link expired. Earlier links for the file stop working. An email that now belongs to an account whose sign-in email is confirmed is refused: staff link it instead. An unconfirmed online account does not block the resend (BR-SIGNUP-005). The resend is audited (`invite`). |
| BR-HH-ACCOUNT-005 | A walk-in file without an email is served at the counter; an online account stays optional. Screens and emails never promise online access before the account is linked. |

Sources: [US-93 #704](https://github.com/B-A-D-R-SL/iris/issues/704) and its
tasks #705 to #709. Logs name the household ID only (`walk_in_account_linked`,
`walk_in_invitation_resent`).

## Pickups (US-44)

The following rule IDs are introduced for review with US-44 (#520).

| Rule ID | Business rule |
| --- | --- |
| BR-RES-001 | Only an active `store_staff` or `store_manager` account assigned to a store can look up or confirm a pickup, and only for reservations on that store's listings. A code that belongs to another store's live reservation is answered "picked up somewhere else", naming no store and no household; any other code is unknown. |
| BR-RES-002 | A pickup is confirmed only while the reservation is `reserved` and the time is within the listing's pickup window, both ends included. The store, status and window are checked again under a row lock when confirming, so the pickup is recorded once, with the confirming staff member and the time. Late confirmation of a no-show is US-45. |
| BR-RES-003 | Before confirming, staff see the household holder's and the alternate's first name and last initial, the listing title, the unit and the quantity. No contact detail or full name is sent. An anonymized household is treated as an unknown code. |
| BR-RES-004 | Pickup codes are unique per listing, not per store. If two `reserved` reservations at the same store share the typed code, the lookup is refused (`ambiguous_code`). The intended fallback is the "today's pickups" list ([US-38 #509](https://github.com/B-A-D-R-SL/iris/issues/509)), which is not built yet, although the refusal message already points staff to it. A finished reservation with the same code never hides a live one. |
| BR-RES-005 | **Default:** Confirming a pickup does not change listing stock: the units stay counted as taken so they are not offered again. |

Codes are compared after removing spaces and changing to uppercase; the length
comes from the reservation's `pickup_code` column (6). BR-RES-001 to BR-RES-005
are checked in `backend/modules/reservations/queries.py` and `services.py`,
the names in `backend/modules/households/domain/names.py`, and the window in
`backend/modules/reservations/domain/pickup.py`.

## Partner applications (US-12)

### BR-PARTNER-05: Recovery of unaccepted manager invitations

Only an active admin may reissue the invitation for an approved application, via
`resend_partner_invitation APPLICATION_UUID --admin-id ADMIN_UUID`. Expire prior
unaccepted manager links and create a fresh invitation atomically; retain the
application decision and its audit event. Refuse accepted invitations and existing
accounts. Failed issuance rolls back expiry changes; send the new email only
after commit, and permit another recovery if delivery fails. The shared worker
checks invitation usability before transport: obsolete/expired/accepted/missing
invitations mark EmailLog failed with `invitation_unavailable`, without a new
transport attempt or retry. This does not recall a message already in flight;
the superseded link remains invalid when used.

### BR-PARTNER-03: Atomic administrator decisions

Only active administrators may decide submitted applications. Approval creates the
store and manager invitation, decision fields and audit event atomically. Already
decided applications cannot be decided again. Receipt, approval, rejection and
reissue emails use the shared notifications service, which queues after commit
and records transport outcomes in EmailLog.

### BR-PARTNER-04: Required rejection reason and storage limit

A rejection needs a nonblank reason, trimmed before saving, with at most **500
characters**. This is the existing `PartnerApplication.decision_reason` storage
and API contract, not an administrator-configurable threshold. Raising it requires
a coordinated model/schema/API change; invitation expiry remains RuleSet data.
The dedicated `partner_application_rejected` email preserves this stored reason
without changing its content, escaping it for HTML. Household status notices
separately accept the validated US-32 reason; other templates do not accept
reasons. These values are absent from EmailLog and application logs.

### BR-PARTNER-01: One open application per contact email

A contact email may have at most one application with status `submitted`, regardless
of letter case. Approved or rejected applications do not prevent another application.
The database enforces this rule, including when submissions arrive concurrently;
the API returns `409 application_already_open` for a duplicate open application.
This implements US-12 AC3.

### BR-PARTNER-02: Shared application limit per client IP

The public application endpoint applies a limit of **5 requests per hour per client
IP**, shared by anonymous and signed-in callers. A port in the client address does
not create another allowance. Requests that reach the throttle count, including
submissions refused with 400 or 409. Authentication refusals, such as a signed-in
session missing its CSRF token (403), happen before throttling and do not count.
Requests over the allowance receive `429 throttled`.

This implements SEC-04 and task #445. The rate is configured in DRF's
`DEFAULT_THROTTLE_RATES`, and trusted proxies through `DRF_NUM_PROXIES`. This is a
best-effort spam limit; concurrent requests can exceed the allowance because DRF's
cache admission checks are not atomic.

## Eligibility (US-16)

The following rule IDs are introduced for review with US-16 (#457).
The eligibility owner and reviewers must confirm them before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-ELIG-001 | Sum the accepted line-199 income of every household member aged 18 or older, using integer cents. |
| BR-ELIG-002 | Household income at or below the applicable LICO threshold is eligible; income above it is not. |
| BR-ELIG-003 | Use the household's full member count to select the threshold; sizes seven or above use the size-seven threshold. |

Threshold values come from the versioned `lico_thresholds` RuleSet,
not from hardcoded values.

## Household size

| Rule ID | Business rule |
| --- | --- |
| BR-HH-001 | Drafts and submissions use the active `household_size.max_people` RuleSet limit, including the holder. Approved seed default: 15 people (14 additional members). Missing configuration prevents size validation; there is no runtime fallback. |

## Duplicate households (US-25)

Approved rules for #479 and #478.

| Rule ID | Business rule |
| --- | --- |
| BR-DUP-001 | The same address and unit, or a member with the same names and birth date, in another open file is a possible duplicate. Suspended files count. Ignore draft, rejected and anonymized files, and files whose `expires_at` is in the past. |
| BR-DUP-002 | Save possible duplicates as review_required with reason POSSIBLE_DUPLICATE. Keep both files. A clean file becomes submitted. Approval is a separate step. |
| BR-DUP-003 | Submissions sharing an address or person wait on PostgreSQL advisory locks. Take locks in a fixed order before the search and hold them until the outer transaction ends. |

Open statuses: `submitted`, `review_required`, `awaiting_visit`,
`approved`, `renewal_needed`, and `suspended`. A missing or future expiry does not
exclude a file.

## Household home (US-27)

| Rule ID | Business rule |
| --- | --- |
| BR-HH-HOME-001 | Only an active beneficiary can see the status and expiry of their own linked, non-anonymized file. The signed-in session identifies the holder. The response contains only status, expiry, days left, the banner flag and refresh timing. |
| BR-HH-HOME-002 | Days left are Montréal calendar days, never below zero. A current approval shows a renewal banner once days left is at or below the active `file_validity.renewal_banner_days` value (default 30). A file with no expiry has no countdown. A missing or invalid banner setting leaves the file summary visible and hides the banner. An approval that reaches its expiry displays `renewal_needed` without changing its stored status. When visible, Home refreshes at the next countdown day. For a current approval it refreshes sooner if the approval expires or a scheduled `file_validity` rule takes effect. |

## Automatic household expiry (US-28)

| Rule ID | Business rule |
| --- | --- |
| BR-HH-EXPIRY-001 | At 02:00 America/Montreal, mark non-anonymized approved files whose `expires_at` is at or before execution time as `renewal_needed`. On the spring clock change, run at 03:00 because 02:00 does not exist. Repeat runs are harmless. Files with no expiry and files in other statuses are unchanged. |
| BR-HH-EXPIRY-002 | Expiry preserves reservations and history. Reservation guards refuse expired, renewal-needed and suspended files independently of the nightly worker (BR-RES-006); history remains available to its holder (BR-RES-011). |

## Household suspension (US-32)

| Rule ID | Business rule |
| --- | --- |
| BR-HH-SUSPEND-001 | Only an active administrator can suspend an approved file or reactivate a suspended file. Both actions require a reason and an audit event. |
| BR-HH-SUSPEND-002 | Suspension preserves the approval expiry, cancels every reserved reservation without a strike, and returns its units to the listing. Reactivation is refused after expiry. |
| BR-HH-SUSPEND-003 | A localized status email, including the workflow's normalized and privacy-validated reason, is queued after commit when the household has an email. A counter-only file without email can still change status. Delivery failure does not undo the change. |
| BR-HH-SUSPEND-004 | A status reason is limited by the active `household_suspension.reason_max_length` RuleSet value (default 500, schema ceiling 2,000). Suspension also retains the existing 500-character `Household.status_reason` model bound; reactivation clears that stored field and may use a longer validated reason under its active rule. Reasons containing personal, identity, document or financial information are refused before an audit event or email job is created. |

## Store administration (US-14)

| Rule ID | Business rule |
| --- | --- |
| BR-STORE-001 | Only an active administrator can use the staff store-administration endpoints to edit, deactivate or reactivate a store. An edit may change the name, address, phone, contact email, opening hours and pickup instructions; never the ID, the B.A.D.R. flag, the partner application link, the timestamps or the active status. The contact email is separate from the store manager's sign-in email, which an edit never changes. Address edits show on every listing of the store. Each edit that changes something records an `update` audit event with the changed field names only. Manager self-service has the narrower scope in BR-STORE-007. |
| BR-STORE-002 | Deactivating a store stops it posting and cancels its `published` listings whose pickup has not ended. Listings and reservations whose pickup already ended are left for the no-show process (US-45). |
| BR-STORE-003 | The `reserved` reservations on those listings become `cancelled_by_store` with no strike, and each one queues a `reservation_cancelled_by_store` email naming the quantity, listing and store, in the household's language, after commit. A household without an email is not emailed. The store, listings, reservations, emails and audit event commit together. |
| BR-STORE-004 | The B.A.D.R. store cannot be deactivated. Deactivating an inactive store or reactivating an active one is refused. Reactivation lets the store post again and restores nothing that was cancelled. |
| BR-STORE-005 | Deactivation and reactivation require a reason of at most 500 trimmed characters without personal, identity, document or financial details. It is stored only in the `deactivate` or `reactivate` audit event; the deactivation event also records the numbers of cancelled listings and reservations. |
| BR-STORE-006 | Opening hours give each day one opening and closing time (`HH:MM`, closing after opening) or mark it closed, with at least one open day. Free-text hours copied from a partner application are kept as read-only notes. |

## Own store profile (US-15, Release 2)

| Rule ID | Business rule |
| --- | --- |
| BR-STORE-007 | An active store manager with an assigned store can read its profile and change exactly `phone`, `email`, `opening_hours` and `pickup_instructions`, including when that store is deactivated or is B.A.D.R. The store is selected from the signed-in account, never from request data. Name, address, identity, status, application link and timestamps are read-only; unknown or forbidden fields refuse the whole change. Other roles are refused. Contact email is normalized to lowercase and never changes the manager's sign-in email. A changed save and its `update` audit event commit together; metadata contains only changed field names, never their values. An unchanged patch creates no audit event. |

Submitted hours follow BR-STORE-006 and retain inherited notes unchanged. A
contact-only PATCH preserves existing unset or notes-only hours; the profile
screen requires a valid weekly schedule for its first save. See the
[store form](forms-and-fields.md#manager-store-profile-us-15) and
[profile API](../03-design/api.md#own-store-profile-us-15).

## Own store team (US-06, Release 2)

| Rule ID | Business rule |
| --- | --- |
| BR-TEAM-001 | An active manager with an assigned store can see its active team and invite `store_staff` and `store_manager` accounts for it. The server resolves the store from the account and supplies team availability and allowed invitation roles. A request with stale account or store preconditions is refused. Store activation is separate from team access. |
| BR-TEAM-002 | A manager can remove `store_staff` accounts from the same store. Removal disables sign-in and existing sessions. Repeating it creates no extra audit event. A manager at the same store can restore a removed staff account by inviting its confirmed email as `store_staff`. Acceptance checks the account and the specific removal, sets a new password, and preserves the identity, role, store assignment and history. Previous sessions stay invalid. Managers cannot remove an active manager. |
| BR-TEAM-003 | The database reserves one unaccepted invitation per store and case-insensitive email. Managers can see, resend or cancel unaccepted, unexpired invitations issued through their team's workflow. Resend invalidates the earlier link and issues a new one. Cancel invalidates the link without issuing a replacement. Partner onboarding links remain operator-managed. Expiry frees the slot on the next issuance. A recorded terminal failure before transport also permits a fresh submission for that email. |
| BR-TEAM-004 | Issuing, resending and cancelling a team invitation records its ID and invited role in the audit log. Removing or restoring staff records an audit event. The manager can choose the invitation language, which defaults to their saved preference. The shared delivery service schedules mail after commit and supplies delivery status to the team screen (BR-NOTIF-002 and BR-NOTIF-003). Audit metadata and operational logs contain no recipient address, token or invitation URL. |

See [US-06 #433](https://github.com/B-A-D-R-SL/iris/issues/433) and the
[team API](../03-design/api.md#own-store-team-us-06).

## Notifications (US-57, US-58, US-61)

| Rule ID | Business rule |
| --- | --- |
| BR-NOTIF-001 | Retry confirmed transient delivery failures using exactly three positive delays from the active `notifications.retry_delays_seconds` RuleSet: defaults **60, 300 and 900 seconds** *(setting)* after successive failures. The initial attempt plus these retries gives at most four attempts. Capture the delay list for each queued send; later rule versions affect new sends. Confirmed permanent failures stop immediately. An abandoned worker's `SENDING` delivery has an unknown provider outcome: mark its EmailLog `FAILED` with `delivery_outcome_unknown`, without automatically resending. Abandoned legacy raw-email jobs, which have no delivery log to reconcile, are failed without retry. These ambiguous deliveries require operator investigation and explicit reissue; `PENDING` and `RETRYING` delivery logs retain normal delivery behavior. |
| BR-NOTIF-002 | Queue delivery after the originating transaction commits. A rollback creates no surviving delivery log or job. Known-template address/context/runtime-email-configuration failures record failed EmailLog metadata with zero attempts and no job, without undoing a valid business action. Unknown template keys remain programmer errors. Delivery and post-commit enqueue failures do not undo committed actions. Business authorization and essential issuance rules remain enforced. There is no atomic-outbox or exactly-once guarantee across the commit/enqueue/provider boundaries. |
| BR-NOTIF-003 | Use a User's persisted preferred language; for a raw recipient use the caller's saved `fr`/`en` preference, defaulting to French. Render only reviewed context fields, with links on the configured application origin. Income and identity/document fields and arbitrary case notes are excluded. Partner rejection accepts US-13's stored reason of at most 500 trimmed characters (BR-PARTNER-04). Household suspension/reactivation accepts the normalized, privacy-validated reason under the producer's active RuleSet (BR-HH-SUSPEND-004); capture supports its 2,000-character schema ceiling so later rule versions do not invalidate pending text. These three templates escape reasons once in HTML; other templates accept none. Record delivery metadata without subject/body/context/reason/token content; application logs also exclude recipient addresses. |
| BR-NOTIF-004 | Delete terminal email-queue job payloads once older than `notifications.job_retention_hours`, default **24 hours** *(setting)*. Cleanup runs hourly, so normal removal is approximately 24–25 hours after the terminal event while the worker is healthy. Pending/running/retrying jobs remain. EmailLog metadata is retained; this cleanup does not implement general EmailLog retention. Legacy jobs on their original default queue require targeted rollout cleanup. |
| BR-NOTIF-005 | At the first worker scan on or after pickup start, issue one `pickup_window_open` email per household, listing and pickup window with a `reserved` reservation (both boundaries included). Sold-out published listings still qualify. The email names the store and item and shows the closing date/time in the saved French/English language and America/Montreal timezone. A database unique constraint on `PickupReminder(household, listing, pickup_start, pickup_end)` prevents duplicate window receipts, including concurrent scans and later reservations in the same window. Each candidate is row-locked and rechecked; its coverage timestamp, window receipt and EmailLog commit together. Files without an email are excluded before row locking and can qualify if a contact is added while the window remains open. Ended windows, cancelled or completed reservations receive no new reminder. Scans run every minute using execution time, normally queueing within one minute while workers are healthy. The receipt records issuance, not delivery: failures follow BR-NOTIF-001/002 and require operator attention when terminal. |
| BR-NOTIF-006 | Only active administrators may list failed emails and verified hard bounces. Return only the record ID, recipient, template key and creation time, newest first in pages of 20. Keep the response private and prevent caching. Exclude message content and provider diagnostics. |
| BR-NOTIF-007 | Record an ACS hard bounce only for a sent email whose provider message ID and recipient match the report. Set `bounced_at` once and log a fixed event without recipient or message data. Preserve `sent_at` and the sent status. A replay must leave the first bounce time unchanged. Request a retry when the receipt is still pending or the database is unavailable. |
| BR-NOTIF-008 | Require a signed Entra bearer token for the configured Event Grid application, tenant, audience and role. An Iris session grants no access. Verify every event's ACS topic before recording any bounce. Refuse unverified requests and log only fixed codes. Retry signing-key outages. |
| BR-NOTIF-009 | If the provider accepts another email with an ID already assigned to a delivery, keep the original association. Mark the new delivery sent without a provider ID, log the conflict without private details and do not resend. |

Reservations owns a separate hourly cleanup applying BR-NOTIF-004's retention
to its `pickup-reminders` queue. Email and reminder cleanups run independently;
failure of one does not skip the other. Terminal scan/cleanup jobs and events
are bounded while active jobs, window receipts and EmailLog metadata remain.

The new `notifications` RuleSet validates exactly three integer delays from
1 to 86,400 seconds and retention from 1 to 168 hours. Missing or invalid active
configuration records a failed notification instead of silently inventing runtime
defaults. Native queue executions govern the retry budget; database failures can
consume an execution without a transport call. EmailLog counts transport attempts
separately. `sent` means successful transport/provider acceptance, not inbox
delivery. Producer workflows and reminder/digest/matching scheduling remain with
their owning stories; US-57 supplies their bilingual templates and calling
contracts. See [US-57 #538](https://github.com/B-A-D-R-SL/iris/issues/538) and the
[notification runbook](../../backend/modules/notifications/README.md).

## Notices of assessment (US-18)

The following rule IDs are introduced with T-03.18.2 (#468), the walk-in
notices of US-18 (#466). The registration owner and reviewers must confirm
them before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-DOC-001 | A filed notice needs the file, the tax year, the line-199 total income in integer cents (0 to `max_income_cents` in rule type `notice_upload`, default 500,000 $ *(setting)*), the name on the notice, the postal code on the notice, the notice date and the "seen in person" answer. |
| BR-DOC-002 | The notice date is after December 31 of the tax year and not after today (Montreal); the tax year is `earliest_tax_year` in rule type `notice_upload` (default 2000 *(setting)*) or later and has ended. Which tax years count for eligibility is decided at approval (`auto_approval.accepted_tax_years`, #469). |
| BR-DOC-003 | "Did not file" needs a reason of 1 to `reason_max_length` characters after trimming (rule type `notice_upload`, default 500 *(setting)*, at most 500) and refuses a file or any notice value. |
| BR-DOC-004 | The file is a JPEG, PNG or PDF recognized from its first bytes (never its name or declared type), not empty, and at most `max_bytes` in rule type `notice_upload` (default 10 MB *(setting)*). |
| BR-DOC-005 | Each adult has at most one current notice. A new entry supersedes the current one; the old row and its file are kept as history (database constraint). |
| BR-DOC-006 | Notice files are never public. Staff get a link valid `link_minutes` in rule type `notice_upload` (default 5 minutes *(setting)*, fixed when the link is issued), signed for one staff user and usable only with that user's session; issuing it is recorded in the audit log. |
| BR-DOC-007 | Notices are recorded only for members aged 18 or older (Montreal date) of a draft walk-in household whose data-processing consent is recorded (PRV-02); without consent the notice is refused before its file is stored. Submission is refused until every adult has a current notice or non-filing reason. |

The limits come from the versioned `notice_upload` RuleSet, not from
hardcoded values. BR-DOC-001 to BR-DOC-004 are checked in
`backend/modules/documents/domain/notice.py`; BR-DOC-005 and BR-DOC-006 in
`backend/modules/documents/services.py` and the `IncomeNotice` constraints;
BR-DOC-007 in `backend/modules/households/notice_services.py` (consent check at
line 32, FIX-30) and, for submission, `backend/modules/households/services.py`.

### Walk-in approval (#469)

Staff record every adult's notice on the draft (BR-DOC-007), submit the file
(US-25 duplicate check), then approve it (BR-DUP-002): approval accepts only
`submitted` files. It refuses a draft ("Submit the file before approving it") and
a `review_required` file, including a `POSSIBLE_DUPLICATE` one ("This file is
already waiting for review"); see `backend/modules/households/approval_services.py`.
Resolving review files is US-66 and US-68.

Every adult needs a current notice or a non-filing reason. Approval rechecks the
notice against the member's current name, ignoring case and accents and allowing
extra middle names. A mismatch, including a holder name corrected after upload,
sets `review_required` with `NAME_MISMATCH`.

Non-filing, an unseen notice, an unaccepted tax year, a postal-code mismatch or
unverified identity also requires review; existing review flags are not cleared.
Non-filers are never counted as zero income. Missing mandatory information
prevents a decision. Accepted tax years come from `auto_approval.accepted_tax_years`.
Otherwise the eligibility service applies LICO: ineligible files are rejected
with `INCOME_ABOVE_LICO`, and eligible files are approved for
`file_validity.approved_months` (seed default **12 calendar months**, Montreal).
Approved files with email receive a beneficiary set-password invitation after
commit. The new-account-only invitation rule still applies: when the email
already has an account, no invitation is sent and staff link that account at
the counter (BR-HH-ACCOUNT-002).

## Listings

### Categories

Every listing belongs to exactly one active category. The category decides two things:

- **Food or not:** a listing in a food category needs a best-before date on or after the pickup end date (margin `best_before_margin_days` in rule type `listing_safety`, default 0 days *(setting)*).
- **Default value:** the estimated value of one unit in this category, for reports. When a store leaves a listing's estimated value empty, the listing is valued at the category's default value × quantity (BR-LIST-006, US-40).

The `code` is the stable identifier used by the API, the database and the partner application form (`goods_categories`); it never changes once a category is in use. Admins can rename or deactivate a category, but a category in use cannot be deleted, only deactivated (US-35). Screens show the name in the user's language.

**Categories (Default, seed file `backend/modules/categories/data/categories.yaml`):**

| Code | Français | English | Food | Default value |
| --- | --- | --- | --- | --- |
| `fruits_vegetables` | Fruits et légumes | Fruits and vegetables | Yes | $5 |
| `bakery` | Boulangerie | Bakery | Yes | $4 |
| `dairy_eggs` | Produits laitiers et œufs | Dairy and eggs | Yes | $6 |
| `meat_fish` | Viandes et poissons | Meat and fish | Yes | $10 |
| `prepared_meals` | Plats préparés | Prepared meals | Yes | $8 |
| `dry_goods` | Épicerie sèche | Dry goods | Yes | $4 |
| `canned_goods` | Conserves | Canned goods | Yes | $3 |
| `frozen` | Surgelés | Frozen food | Yes | $7 |
| `beverages` | Boissons | Beverages | Yes | $3 |
| `baby_food` | Alimentation pour bébé | Baby food | Yes | $5 |
| `hygiene` | Hygiène personnelle | Personal hygiene | No | $5 |
| `household_cleaning` | Produits ménagers | Household cleaning | No | $5 |
| `baby_care` | Soins pour bébé | Baby care | No | $8 |
| `clothing` | Vêtements | Clothing | No | $10 |
| `school_supplies` | Fournitures scolaires | School supplies | No | $5 |
| `other` | Autre | Other | No | $5 |

Default values are stored in cents (`default_value_cents`, $5 = `500`).

### Category management rules (US-35)

The following rule IDs are introduced for review with US-35 (#501).
The categories owner and reviewers must confirm them before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-CAT-001 | A category's default value is from 0 to the listing value limit (`estimated_value_max_cents` in rule type `listing_posting`, default $1,000 *(setting)*). On an edit it is checked only when it changes, so a later, lower limit does not block renaming or deactivating an older category. |
| BR-CAT-002 | A category's code is unique and cannot change after creation. |
| BR-CAT-003 | A category is never deleted, only deactivated; a deactivated category is not offered for new listings, and listings that already use it keep it. Only admins manage categories. |

The value limit comes from the versioned `listing_posting` RuleSet, not from a
hardcoded value. BR-CAT-001 is checked in
`backend/modules/categories/domain/rules.py`; BR-CAT-002 and BR-CAT-003 in
`backend/modules/categories/services.py`.

### Prohibited items

Stores never post these items (Default):

- Alcohol
- Tobacco and vaping products
- Cannabis
- Prescription or over-the-counter medication
- Opened or home-made food
- Recalled products
- Infant formula past its date
- Weapons

Prohibited items have **no category**, so they cannot be posted through any category. Staff tick **"Safe and allowed"** on every post to confirm the goods are safe and contain no prohibited item; the confirmation is stored with who and when, and a listing cannot be published without it. The rule type `listing_safety` keeps a list of prohibited category codes *(setting)*, empty by default because no category above is prohibited; publishing a new `listing_safety` version with a code stops new posts in that category (a developer step until US-69 adds a settings screen).

### Safety rules (US-34)

The following rule IDs are introduced for review with US-34 (#497).
The listings owner and reviewers must confirm them before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-LIST-001 | Every listing needs the "Safe and allowed" confirmation, stored with who and when. |
| BR-LIST-002 | A listing in a category on the `listing_safety` prohibited list cannot be posted, and the posting form does not offer that category. |
| BR-LIST-003 | A food listing needs a best-before date on or after the pickup end date (Montreal time) plus `best_before_margin_days`; a non-food listing ignores it. |

The margin and the prohibited list come from the versioned `listing_safety`
RuleSet, not from hardcoded values. The rules are checked in
`backend/modules/listings/domain/safety.py`.

### Browsing rules (US-36)

The following rule IDs are introduced for review with US-36 (#504).
The listings owner and reviewers must confirm them before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-LIST-004 | An approved household (status `approved` and not expired) sees a listing when it is published, has units left and its pickup has not ended. Until tiers exist (US-51), every approved household sees every such listing. |
| BR-LIST-005 | The "pickup today" filter keeps visible listings whose pickup starts before the next midnight, Montreal time, including a window that started the day before. |

Visibility is decided only in `listings.queries.visible_listings`; the end of
the day comes from `backend/modules/listings/domain/browsing.py`.

### Valuation rules (US-40)

The following rule ID is introduced for review with US-40 (#511).
The listings owner and reviewers must confirm it before merge.

| Rule ID | Business rule |
| --- | --- |
| BR-LIST-006 | A listing's estimated value is the value of one unit. When the store leaves it empty, the category's default value is used instead; a typed $0 stays $0. The default is applied when the value is read and never saved on the listing, so changing a category's default re-values the listings that have no value of their own. A listing is worth its unit value × quantity. |

The rule is in `backend/modules/listings/domain/valuation.py`; reports read
the values through `listings.queries.estimated_values` (US-72).

## Reserving (US-41)

The following rule IDs are introduced for review with US-41 (#513). They
start at BR-RES-006 because US-44 (#520) uses BR-RES-001 to BR-RES-005.

| Rule ID | Business rule |
| --- | --- |
| BR-RES-006 | Only a household with status `approved` that has not expired can reserve. Expiry is checked against `expires_at`, so an expired file whose saved status is still `approved` is refused (including between nightly expiry jobs). Only the moment of reserving counts: the pickup window may fall after the file expires (team decision, 2026-12-15). Being blocked by strikes will be added with the strikes story. |
| BR-RES-007 | A household's reservations on one listing, counting only those still `reserved`, add up to at most the listing's `max_per_household`. Two reservations of 1 on a listing with a maximum of 2 are allowed; a third is not. |
| BR-RES-008 | A household has fewer active (`reserved`) reservations than `reservations.max_active_per_household` (default 3, a setting) before it can reserve again. Picked-up, cancelled and no-show reservations do not count. The household's row is locked while reserving, so two phones at once cannot pass the limit together. |
| BR-RES-009 | Units are taken with one conditional SQL update, only while the listing is published, its pickup has not ended and enough units are left, in the same transaction as the reservation insert. Simultaneous reservations never over-book. |
| BR-RES-010 | **Default:** The pickup code is fixed at 6 characters from `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (no look-alike characters), drawn at random and unique per listing; a clash draws a new code. The length is fixed at 6 (the database column holds 6 characters) and is not a rule setting. **Exception (test fixtures):** the fictional seed data uses the codes `000001`, `000002`, … (`backend/iris/seedset.py`, `pickup_code=f"{number:06d}"`), which contain `0` and `1`. They are written directly by `manage.py seed`, not drawn by the reservation service, so they are predictable demo and test values only; real reservations always use the alphabet above. |

The limits are checked in `backend/modules/reservations/domain/limits.py`, the
code in `domain/codes.py`, the reservation in `services.py`, the household
lock in `households.services.lock_approved_household`, and the stock update in
`listings.services.take_units`. A listing that cannot be seen
(`visible_listings`, BR-LIST-004) cannot be reserved either, so tier delays
(US-51) will apply to reserving as well.

## Pickup history (US-48)

The following rule IDs are introduced for review with US-48 (#527).

| Rule ID | Business rule |
| --- | --- |
| BR-RES-011 | Only an active beneficiary sees a pickup history, and only the reservations of the household that account holds (`Household.holder`). The household comes from the signed-in account, never from the request. The file's status does not matter: a suspended, expired or renewal-needed household still sees what it received. An account that holds no household, or whose household was anonymized, sees an empty history. Other roles are refused. |
| BR-RES-012 | Each reservation shows its item, quantity, store, status and date: the pickup time once picked up, otherwise the pickup window. Upcoming reservations (`reserved`, and the pickup window not ended, the end included as for confirming in BR-RES-002) come first, soonest first, with their pickup code. Every other reservation follows, latest pickup window first, without its code, because it can no longer be used. A `reserved` reservation whose window ended stays `reserved` until no-shows are closed (US-46), but is listed as past. |

BR-RES-011 is checked in `backend/modules/households/queries.py`
(`held_household_id`) and `backend/modules/reservations/api/history_views.py`,
BR-RES-012 in `backend/modules/reservations/queries.py` (`household_history`).

## QR code and confirmation email (US-42)

The following rule IDs are introduced for review with US-42 (#518).

| Rule ID | Business rule |
| --- | --- |
| BR-RES-013 | A reservation's QR code encodes `IRIS:<reservation id>:<pickup code>`, for example `IRIS:3fa85f64-5717-4562-b3fc-2c963f66afa6:K7M2QX`. The household can show it, as well as the code, on the « C'est réservé! » screen and on each upcoming reservation. The store's scan screen (US-44) reads the 6-character code from it. |
| BR-RES-014 | After each reservation, the account that reserved gets one confirmation email in the language it chose (BR-NOTIF-003): what was reserved (item × quantity), the store's name and address, the pickup window in Montréal time and the pickup code, with a link to sign in. It names no one and carries no other personal details. It is queued only if the reservation is saved, and a delivery problem never undoes the reservation. |

BR-RES-013 is built in `frontend/src/features/reservations/qr.ts`, BR-RES-014 in
`backend/modules/reservations/domain/confirmation.py`, the notifications
`reservation_confirmed` templates and `domain/pickup_details.py`.

## Cancelling a reservation (US-43)

The following rule IDs are introduced for review with US-43 (#519).

| Rule ID | Business rule |
| --- | --- |
| BR-RES-015 | A household can cancel its own reservation while it is `reserved` and its pickup window has not ended (the end included, as in BR-RES-002). A reservation that is picked up, already cancelled, a no-show or past its window is refused and nothing changes. Another household's reservation is answered as unknown. The file's status does not matter: an expired household can still cancel, because that only gives goods back. |
| BR-RES-016 | Cancelling returns every unit to the listing at once, so another household can reserve them. Before the window starts it is an ordinary cancellation; from the start of the window it is marked `late_cancel`. Neither gives a strike. The status and the units change in one transaction, so simultaneous cancellations return the units once, and a reservation is never both cancelled and picked up. No email is sent. |

BR-RES-015 and BR-RES-016 are decided in
`backend/modules/reservations/domain/cancellation.py` and applied in
`cancellation_services.py`.
