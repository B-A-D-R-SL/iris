# Listings module

**Owner pair:** Goods
**Status:** Posting (US-33), safety checks (US-34), browsing queries (US-36) and
estimated values (US-40) implemented

Photo uploads use the configured private Azure/Azurite adapter (FIX-02), with
Pillow processing, compensating cleanup and five-minute read links on authorized
browse cards. See [configuration and verification](../../../docs/guides/listing-photo-storage.md).

## Responsibility

Own the listings feature boundary within the Iris modular monolith.

## Layers

- `api/`: HTTP validation, permissions, and routing
- `domain/`: Pure Python business rules; no Django dependencies
- `services.py`: Public write operations and transactions
- `queries.py`: Public read-only operations
- `models.py`: Module-owned Django models
- `tests/`: Domain, service, and API tests

## Public functions

- `services.post_listing(store, user, data)`: publish a listing for the user's
  assigned active store after the posting checks (US-33) and the safety checks
  (US-34).
- `queries.categories_for_posting(at=...)`: the active categories a store may
  post in, with prohibited codes left out (US-34).
- `queries.pickup_listings(store_id)`: the store's listings as plain values
  (title, unit, pickup window) for pickup lookup and confirmation (US-44).
- `queries.visible_listings(household_id, now)`: the listings a household can
  see (BR-LIST-004). This is the only place visibility is decided; tier delays
  (US-51) belong here. With no approved household (`None`) nothing is visible.
- `queries.browse_listings(household_id, now, category=, store=,
  pickup_today=)`: visible listings as card dictionaries, filtered and sorted
  by pickup start (US-36). The store's name and address come in the same query.
- `queries.reservable_listing(household_id, listing_id, now)` (US-41): the
  `max_per_household` and `units_left` of a listing the household can see, or
  None. An open listing with no units left comes back with `units_left` 0, so
  the household hears "sold out".
- `services.take_units(listing_id, quantity, now=)` (US-41): count units as
  reserved with one conditional UPDATE (published, pickup not ended, enough
  left), inside the caller's transaction. The only code that changes
  `quantity_reserved` upward; True when the units were taken (BR-RES-009).
- `services.cancel_all_for_store(store_id, now=)` (US-14): lock and cancel the
  store's published listings whose pickup has not ended, inside the caller's
  transaction; returns their IDs. Ended listings are left for no-shows (BR-STORE-002).
- `queries.open_listing_counts(store_ids, now)`, `queries.open_listing_ids(store_id, now)`
  and `queries.cancellation_details(listing_ids)` (US-14): what a deactivation
  would cancel, and the titles for its emails.
- `queries.confirmation_details(listing_id)` (US-42): the title, pickup window,
  and store name and address the reservation confirmation email shows.
- `queries.pickup_window_of(listing_ref)` (US-48): the listing's
  `pickup_start` and `pickup_end` as subqueries, so reservations can sort a
  household's history by pickup window without reading this module's tables.
- `queries.estimated_values(listing_ids)` (US-40): each listing's
  `unit_value_cents` (the store's value per unit, or the category default when
  it left it empty), `total_value_cents` (× `quantity_total`), `is_default` and
  `category_code`, any status, by listing ID, in one query (BR-LIST-006). For
  the value-redistributed report (US-72).
- `queries.reserved_listing_details(listing_ids)` (US-48): title, unit and
  store (the same `store_*` names as a browse card) of each listing, any
  status, by listing ID: one query for a page of history.

## Endpoints

- `POST /api/store/listings/`: post a listing (store staff and managers).
- `GET /api/store/listings/categories/`: categories for the posting form
  (store staff and managers).
- `GET /api/listings/` (US-36) is served by the reservations module, because
  only reservations may read both households (approval) and listings. It calls
  `browse_listings`.

## Business rules

- `domain/posting.py`: field limits from rule type `listing_posting` (US-33).
- `domain/safety.py`: safety rules from rule type `listing_safety` (US-34): the
  safe-and-allowed tick, the food best-before date, and prohibited categories.
  See `docs/guides/listing-posting.md`, section 10.
- `domain/browsing.py`: where "today" ends for the pickup-today filter
  (BR-LIST-005, US-36).

## Architectural rules

Other modules must communicate through public services or queries.
Do not import another module's models or internal domain code.

## Audit events

No audit events are implemented as part of SET-14.
Document emitted event names here when the module's
business workflows are implemented.
