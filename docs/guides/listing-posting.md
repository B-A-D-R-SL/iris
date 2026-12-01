<!-- AI contribution: 50% or more AI-generated -->

# Understanding the US-33 listing-posting backend

This guide explains the backend work for **T-05.33.3 (#494)** and its
**T-05.33.1 tests (#492)**, under **US-33 (#491): Post a listing**.

The goal is to let an authorized store worker publish an offer, such as five
loaves of bread available for pickup. The backend checks the request and saves
the listing through `POST /api/store/listings/`.

**The posting workflow is complete on `main` (checked at `c13fc04`, November 17,
2026):** accounts carry a role and store (US-01), the private photo-storage
adapter is connected (FIX-02), and the US-34 safety checks run on every post
(see [section 10](#10-us-34-safety-checks)). Some unit tests still use stand-ins
for speed; see [section 7](#7-how-the-tests-work-without-the-unfinished-integrations).
This guide was first written before those integrations; the sections below are
updated to match.

## 1. What can someone do today?

| Part | Current behavior |
| --- | --- |
| Posting endpoint | Accepts and validates a request, checks permissions, and can save a published listing when its required dependencies are available. |
| Posting form | Implemented at `/store/listings/new`, including category selection, pickup fields, confirmation, and publication/error feedback. |
| Frontend API client | Implemented: sends JSON or multipart data to the posting endpoint with CSRF and language headers, and maps 400 field errors back to the form. |
| Real accounts | Implemented: the custom `User` model (`backend/modules/accounts/models.py`) has `role` and `store`. Active `store_staff` and `store_manager` accounts with a store can post for that store only; other roles are refused. `manage.py seed` creates fictional store accounts for local use. |
| Safety checks | The backend runs US-34's safety rule: the safe-and-allowed tick, the food best-before date, and prohibited categories. See [section 10](#10-us-34-safety-checks). |
| Photos | Implemented (FIX-02): size, declared type and JPEG/PNG signatures are checked, then `backend/adapters/photos.py` decodes, reorients, resizes and strips metadata, and `backend/adapters/blob_photos.py` uploads privately (Azurite locally). Some tests use a fake store. See the [storage guide](listing-photo-storage.md). |
| Tests | Exercise the backend with temporary PostgreSQL records; service and API tests can inject fake photo stores and safety checkers. |

The form, API client, accounts and photo storage are all connected. Posting with
a photo needs a configured photo store (`LISTING_PHOTO_STORE_BACKEND`); see the
[storage guide](listing-photo-storage.md).

## 2. The main ideas

| Term | Meaning in this feature |
| --- | --- |
| API endpoint | The address that receives a request: `POST /api/store/listings/`. |
| Serializer | Converts request values into Python types, checks the request's structure, and selects which values appear in a response. |
| Domain rule | A business check, such as whether the pickup window is long enough. These checks use plain Python and do not query the database. |
| Service | Coordinates permissions, rules, integrations, and database writes. |
| Model | Describes a database record. The existing `Listing` model stores the offer. |
| Transaction | Groups database changes so a failed operation can roll them back. |
| Protocol | Describes the interface an integration must provide, without implementing it. |
| Test fake | A substitute used only in tests, such as a safety checker that returns a chosen result. |

## 3. How a posting request moves through the code

```mermaid
flowchart TD
    A[POST /api/store/listings/] --> B[Authenticate and check posting role]
    B --> C[Serializer checks and converts request fields]
    C --> D[Service checks store ownership and loads active rules]
    D --> E[Domain validates the posting limits]
    E --> F[Required safety checker evaluates the listing]
    F --> G[Optional photo checks and storage adapter]
    G --> H[Save the published Listing]
    H --> I[Return 201 with public listing fields]
```

For example, when a store worker submits five loaves of bread:

1. Django/DRF authenticates the request. Real cookie sessions require CSRF
   protection. Only active `store_staff` or `store_manager` accounts with a
   UUID store assignment can post.
2. The serializer reads the fields. It rejects unknown fields and attempts to
   submit server-owned values, such as `status`, `published_at`, or `photo_ref`.
3. The view checks any supplied store against the assigned store. The service
   repeats the ownership check so other service callers must follow it too.
4. Inside a database transaction, the service loads and locks the store and
   category through their modules' public queries. Both must be active.
5. The service selects the `listing_posting` and `listing_safety` rule versions
   effective at one server timestamp. Missing versions or incompatible posting
   rule keys produce a controlled unavailable response.
6. `check_posting()` returns field/reason pairs for invalid business values.
   An empty list means these posting checks passed. The separate safety checker
   must also approve the request.
7. If a photo is present, the service limits the bytes read, checks that its
   signature matches the declared JPEG/PNG type, and calls the storage adapter.
8. The service sets the creator, confirmation/publication timestamps, published
   status, and zero initial reservations, then saves the listing.
9. The output serializer builds the response. Location comes from the store;
   the private photo reference stays internal.

An error stops the flow. Failed database work rolls back. If an image was
already stored, the service attempts to delete it; cleanup failure is logged
without exposing the reference or provider error details.

## 4. Where to read the code

These links are a reading map, not a claim that every listed file was newly
created. In particular, the Listing model and its migration predate the
posting service/API work.

| File | Job |
| --- | --- |
| [API routes](../../backend/modules/listings/api/urls.py) and [project routes](../../backend/iris/urls.py) | Connect the URL to the posting view. |
| [API view](../../backend/modules/listings/api/views.py) | Handle POST, call the service, and translate exceptions into HTTP responses. |
| [API permissions](../../backend/modules/listings/api/permissions.py) | Apply the posting-account check at the HTTP boundary. |
| [Serializers](../../backend/modules/listings/api/serializers.py) | Define request/response fields, require timezone offsets, reject unknown inputs, and omit private photo references. |
| [Shared permissions](../../backend/modules/listings/permissions.py) | Check account activity, posting role, and assigned store. Django's `is_staff` flag alone grants no posting rights. |
| [Posting domain](../../backend/modules/listings/domain/posting.py) | Define `ListingInput`, `PostingLimits`, and `Refusal`; validate business values without database access. |
| [Safety rule](../../backend/modules/listings/domain/safety.py) | US-34: `check(listing_data, category, rules)` returns every safety refusal; `read_settings(rules)` checks every `listing_safety` value and is shared with the categories endpoint. |
| [Listing queries](../../backend/modules/listings/queries.py) | US-34: `categories_for_posting(at=...)`, the active categories minus prohibited ones, for the form. |
| [Posting service](../../backend/modules/listings/services.py) | Coordinate rules, safety, photos, transactions, and publication. Start here after reading the request flow above. |
| [Integration contracts](../../backend/modules/listings/contracts.py) | Specify the required safety-checker and photo-store interfaces. |
| [Listing model](../../backend/modules/listings/models.py) | Define stored fields, relationships, and database constraints. API `quantity` maps to model `quantity_total`. |
| [Store queries](../../backend/modules/stores/queries.py) and [category queries](../../backend/modules/categories/queries.py) | Expose reads through the owning modules, including the posting locks. |
| [Rule schemas/defaults](../../backend/modules/rules/domain/schemas.py) | Define configurable posting limits and validate rule configuration. |
| [French source catalog](../../backend/modules/listings/locale/fr/LC_MESSAGES/django.po) | Translate backend messages. The accompanying `.mo` is its compiled runtime catalog. |
| [Generated TypeScript types](../../frontend/src/shared/api/generated.d.ts) | Describe the API to frontend code. Generated types do not create a screen. |
| [Posting form](../../frontend/src/areas/store/pages/NewListing.tsx) and [form helpers](../../frontend/src/areas/store/pages/newListingForm.ts) | Collect required, correctly formatted values and display the API's posting-limit and safety errors. |
| [Frontend posting client](../../frontend/src/features/listings/api.ts) | Submit the request with session/CSRF and language handling; expose API failures to the form. |

The `__init__.py` files mark the API and domain directories as Python packages.
They do not contain the posting rules or database operations.

Inside the domain code:

- `ListingInput` groups the submitted values into one typed object.
- `PostingLimits` groups the limits supplied by the active rule version.
- `Refusal("quantity", "quantity_range")` identifies a failed field and reason.
- `check_posting(data, limits, now=...)` returns a list of these refusals.
- The service turns refusal codes into translated field messages.

These data classes keep inputs and results understandable. They are separate
from Django models because they do not represent database tables.

## 5. What gets checked?

The following are the configured defaults. The service reads active rule
versions rather than hard-coding these limits into its validation flow.

| Input | Default rule |
| --- | --- |
| Title | 2-80 characters after trimming. |
| Description | Optional; at most 500 characters. |
| Quantity | Integer from 1 to 999; defaults to 1. |
| Unit | `item` or `bundle`; defaults to `item`. |
| Household limit | Integer from 1 to 10; defaults to 1. |
| Estimated value | Optional integer cents per unit, from 0 to 100,000. Omission stays null: posting never fills in the category value. `queries.estimated_values` applies the category default when the value is read (US-40, BR-LIST-006). |
| Pickup start | Between now and seven days ahead. |
| Pickup duration | 30 minutes to 12 hours. |
| Pickup datetimes | Must include a timezone offset; responses use UTC. Elapsed-time checks account for daylight-saving changes. |
| Safe-and-allowed confirmation | Must be true. Checked by the posting rules and again by the safety rule. |
| Best-before date | Food only: on or after the pickup's last day (Montreal time) plus `best_before_margin_days`. Non-food ignores it. |
| Category | Must be active and not on `prohibited_category_codes`. |
| Photo | Optional JPEG/PNG, at most 5 MiB, with a matching byte signature. The adapter receives a 1280-pixel maximum dimension. |

Signature checks do not prove that an entire image is valid. The photo adapter
(FIX-02, `backend/adapters/photos.py`) then decodes and verifies the image,
strips its metadata, resizes it and stores it privately; see the
[storage guide](listing-photo-storage.md).

## 6. Request and response examples

This JSON is a template. Replace every `<...>` value with a real category code
or future ISO datetime before using it. It also requires a valid session,
CSRF token, account assignment, and rule versions.

```json
{
  "category": "<existing active category code, for example bakery>",
  "title": "Surplus bread",
  "quantity": 5,
  "unit": "item",
  "max_per_household": 1,
  "pickup_start": "<future ISO datetime with timezone offset>",
  "pickup_end": "<later ISO datetime with timezone offset>",
  "safe_and_allowed": true
}
```

For a datetime, use a value such as `2026-10-29T20:00:00Z`, adjusting the date
when testing so it meets the active pickup rules. `Z` means UTC.

The store is normally derived from the account. Supplying a different store
returns 403. A photo uses multipart form data rather than a JSON file value.

| HTTP status | Meaning |
| --- | --- |
| 201 | The listing was saved and published. |
| 400 | Request or business values were invalid; inspect `fields`. |
| 403 | Authentication, posting permission, store ownership, or session CSRF checks refused the request. |
| 503 | A required rule version or integration is unavailable, or posting-rule keys are incompatible. |
| 405 | The method is unsupported here. This endpoint does not implement browsing, editing, or cancellation. |

For example, an English quantity error has this shape:

```json
{
  "code": "validation_error",
  "message": "Check the highlighted fields.",
  "fields": {
    "quantity": ["Enter a quantity from 1 to 999."]
  }
}
```

The [API conventions](../03-design/api.md#conventions) specify error messages
in the user's language, using `Accept-Language: en` or `fr`. Django handles
backend translations; the frontend's translation JSON files serve a separate
runtime. Sending translated API errors does not implement frontend UI.

The backend uses Django's ORM for database operations. Input validation and
server-owned fields add protection, but validation is not HTML sanitization;
the UI must display listing text as text (React escapes it by default).

## 7. How the tests work without the unfinished integrations

(The heading is kept for existing links. The integrations are now finished; the
tests below still use stand-ins where they keep a test fast and focused.)

Tests create real records in Django's temporary PostgreSQL test database.
They do not insert fake users or offers into the development database.

| Test file | What it checks |
| --- | --- |
| [Fixtures](../../backend/modules/listings/tests/conftest.py) | Create users, stores, categories, and rule versions; freeze the clock; attach test-only role/store attributes. |
| [Posting rules](../../backend/modules/listings/tests/test_posting_rules.py) | Field boundaries, configurable limits, and timezone/daylight-saving behavior. |
| [Rule configuration](../../backend/modules/listings/tests/test_posting_configuration.py) | Bounds and consistency of the versioned posting configuration. |
| [Service tests](../../backend/modules/listings/tests/test_post_listing_service.py) | Real database writes, ownership, rule selection, safety refusals, malformed rule keys, photo signatures, and cleanup after save failure. |
| [API tests](../../backend/modules/listings/tests/test_post_listing_api.py) | HTTP/database behavior, roles, rejected server fields, CSRF, translated errors, 503 responses, and exclusion of private references from responses/schema. |

Most API tests use DRF's `force_authenticate()` with a test user. This bypasses
login only: the view/service authorization still runs. A separate real-session
test verifies CSRF refusal. These are not tests of the complete US-01 login flow.

Fake safety checkers return chosen results. Fake photo adapters record calls
and return an internal reference. This verifies how our backend uses those
contracts, not real image processing/cloud storage. US-34's own tests
(`test_safety*.py`, section 10) run the real safety rule instead.
There is no always-passing safety checker installed in the running app.

## 8. Running the checks on Windows

Open Docker Desktop. Run commands in PowerShell from the repository root,
the directory containing `docker-compose.yml`.

For the per-user Docker Desktop installation used during this work:

```powershell
$irisDocker = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
& $irisDocker compose up --build --watch
```

Keep that terminal open. In a **second PowerShell terminal at the repository
root**, set the variable again and run the tests:

```powershell
$irisDocker = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'

# Listing tests only
& $irisDocker compose exec backend python -m pytest modules/listings -v

# Full backend suite, including the configured 70% coverage gate
& $irisDocker compose exec backend python -m pytest --cov
```

If Docker is installed elsewhere, adjust `$irisDocker`. If `docker` already
works on PATH, replace `& $irisDocker` with `docker`. PowerShell variables do
not carry over to a new terminal.

The Compose backend already receives `DJANGO_SECRET_KEY` and `DATABASE_URL`.
The PostgreSQL container must be available for database tests. No manual test
user seed is needed. A direct host run needs those environment variables set
and the host database port, documented in the [README](../../README.md).

Other backend checks, in the second terminal:

```powershell
& $irisDocker compose exec backend ruff check .
& $irisDocker compose exec backend ruff format --check .
& $irisDocker compose exec backend mypy .
& $irisDocker compose exec backend lint-imports
& $irisDocker compose exec backend python manage.py check
& $irisDocker compose exec backend python manage.py makemigrations --check --dry-run
```

See the [API generation guide](api-generation.md) when changing the response
schema. Regenerate the TypeScript declarations and run the drift check rather
than editing generated types by hand.

### Recorded verification

PR review verification on 2026-10-30 recorded **255 backend tests passing
with 90.38% coverage**, above the 70% gate. Pure posting rules had 100% coverage.
The frontend suite passed **227 tests**, including five additional regression
cases beyond the previously reported 222. Counts may change as teammates add tests.

This review pass checked Ruff lint/format, mypy, import-linter contracts,
frontend type checking, production build, ESLint, changed-file formatting,
and Git whitespace. Earlier implementation verification also passed Django
system/migration checks, OpenAPI validation, and generated-type drift checks.
Those earlier generator tests recorded seven passes and one expected
Python-only skip in schema-stdin mode.

Earlier wider checks reported unrelated frontend CRLF formatting differences
and dependency-audit findings. They were outside these fixes; the results
above do not claim that every repository-wide audit or hosted CI check passed.

## 9. Integration status

All the integrations this guide originally waited for are connected on `main`:

1. **US-01 accounts:** done. The custom `User` model carries `role` and `store`,
   and sign-in uses allauth browser sessions ([US-01 #422](https://github.com/B-A-D-R-SL/iris/issues/422)).
2. **US-34 safety:** done; see [section 10](#10-us-34-safety-checks).
3. **Photo storage:** done, connected by FIX-02 through `LISTING_PHOTO_STORE_BACKEND`.
   The adapter processes images, uploads privately, deletes failed posts' photos
   and creates five-minute read links for authorized browse results. See the
   [storage guide](listing-photo-storage.md) for local configuration and tests.
4. **Rule versions:** `seed_rules` loads the posting defaults; tests publish their
   own temporary versions.
5. **Review and acceptance:** US-33 ([#491](https://github.com/B-A-D-R-SL/iris/issues/491))
   is closed. Editing, reposting and a "My listings" screen are not built.

For the wider design, read the [architecture](../04-architecture/architecture.md),
[API contract](../03-design/api.md), and
[form requirements](../02-requirements/forms-and-fields.md).

## 10. US-34 safety checks

US-34 (#497) adds the safety rules that every post must pass before it is
published. Posting runs them automatically; there is no separate endpoint.

| Rule | Refused when | Field and message (English) |
| --- | --- | --- |
| Safe and allowed | The box is not ticked. Who ticked it and when is saved as `safe_confirmed_by` / `safe_confirmed_at`. | `safe_and_allowed`: "Tick this box to publish." |
| Prohibited category | The category's code is in `listing_safety.prohibited_category_codes` (empty by default). | `category`: "This category can't be posted. Choose another one." |
| Food best-before date | A food category has no best-before date, or one earlier than the pickup's last day plus `best_before_margin_days` (default 0). | `best_before`: "Enter a best-before date. It is required for food." or "Choose Oct. 27, 2026 or later (end of pickup)." |

How it works:

- `domain/safety.py` holds the pure rule. It returns **every** refusal, so the
  form can mark each field at once.
- The service gives it the pickup's last day **in Montreal time**. A pickup that
  ends at 21:30 in Montreal is already the next day in UTC; comparing UTC dates
  would wrongly refuse a best-before date on the pickup day.
- `Refusal` has optional `params`. The service formats a date parameter in the
  user's language with a short month, as in the mockup ("10 oct. 2026" /
  "Oct. 10, 2026").
- Malformed `listing_safety` values give a generic translated 503
  ("Posting is temporarily unavailable."); logs retain `safety_rules_invalid`.
- The rule repeats the safe-and-allowed check that `check_posting` already
  makes, so later edit and repost stories can reuse all three rules at once.

Prohibited categories are also hidden from the form. `GET
/api/store/listings/categories/` (store staff and managers only) returns the
active categories minus the prohibited ones, in the same shape as
`GET /api/categories/`, and the posting form uses it instead of the public list.
The public list is unchanged, so the partner application and the staff
Categories page still show every active category.

The "See the list of prohibited items" links in the form are placeholders: they
are announced as unavailable and do nothing until a later story builds the list.

Tests:

| Test file | What it checks |
| --- | --- |
| [Safety rule](../../backend/modules/listings/tests/test_safety.py) | One or more tests per refusal reason, the margin boundaries, non-food, several refusals at once, and malformed rules or dates. |
| [Safety through the service](../../backend/modules/listings/tests/test_safety_service.py) | The real rule with PostgreSQL: who and when, the Montreal-day case, a newer rule version's margin, prohibited categories, French messages, and 503 on bad rules. |
| [Safety through the API](../../backend/modules/listings/tests/test_safety_api.py) | The main path over HTTP, French and English messages, and the categories endpoint: allowed and refused for every role, read-only, prohibited codes left out, missing or malformed rules. |
| [Posting form](../../frontend/src/areas/store/pages/NewListing.test.tsx) and [client](../../frontend/src/features/listings/api.test.ts) | Only the server's categories are offered, safety messages appear under their fields in both languages, and the placeholder links. |


## FIX-01 failure handling and naming

Posting dependencies return the same translated 503 message,
"Posting is temporarily unavailable." Internal reasons appear only in
structured logs; validation refusals keep their existing field messages.
Publication success is logged after transaction commit. Photo cleanup retains
the original posting failure and its opaque orphan reference.

The existing API `quantity` field maps to `Listing.quantity_total` in storage.
It is retained for compatibility with store clients and generated API types.
This compatibility exception should also be recorded on the wiki's Naming
Conventions page when preparing the FIX-01 pull request.
