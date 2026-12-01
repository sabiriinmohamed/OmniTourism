# Requirements checklist: Challenge 08 OmniTourism

This file checks the system section by section against *08_OmniTourism_Challenge.pdf*. For each requirement it shows where it is implemented, and **Test** gives the automated test that proves it (`backend/core/tests.py`, 24 tests).

## §1 Business problem and users
| Requirement | Status | Where |
|---|---|---|
| Working MVP, not static screens | ✅ | React → REST API → PostgreSQL; all screens read and write live data |
| Realistic records, fictional seed data | ✅ | `manage.py seed_demo`: 10 destinations (Somalia, Kenya, USA), 11 packages, 44 departures, suppliers, travelers, bookings |
| Validation, end-to-end actions, permissions, reports | ✅ | See §2, §5, §9 and §11 below |
| Roles: Traveler, Travel Agent, Supplier, Admin | ✅ | `User.role`; demo logins `traveler`, `agent`, `supplier`, `admin` |

## §2 End-to-end business logic
| Step | State change / DB write | UI feedback | Test |
|---|---|---|---|
| 1 Search destination | Read: search across `Destination` and `Package` | Discovery: search, filters, empty state | `test_full_workflow` |
| 2 Select package | Read: package with departures, itinerary and policy | Package detail, stepper step 2 | `test_full_workflow` |
| 3 Check seats | `SeatHold` created (15-min expiry); seats removed from availability | Seat meter, availability message, countdown timer | `test_capacity_enforced_and_hold_expiry` |
| 4 Quote | `Quote` created (price, group discount, tax, valid until) | Price breakdown, quote reference toast | `test_full_workflow` |
| 5 Reserve | `Booking` + `TravelerBooking` + `TravelDocument` checklist; `Departure.seats_booked` increases; hold → converted, quote → accepted | Booking reference, payment deadline | `test_full_workflow`, `test_group_reservation_discount_and_group_name` |
| 6 Simulated payment | `Payment` created (succeeded or failed); booking → confirmed and paid | Decline message or success toast | `test_full_workflow` |
| 7 Itinerary confirmation | `Itinerary` copied from the package template, status confirmed, confirmation code `ITN-…` | Confirmation page and itinerary view | `test_full_workflow` |

## §3 Core business rules
| Rule | Status | Where / Test |
|---|---|---|
| Hold inventory temporarily | ✅ | `SeatHold` with `expires_at`; `expire_stale_records()` runs on each request and from cron (`expire_holds`). Test: `test_capacity_enforced_and_hold_expiry`, `test_expired_hold_cannot_be_quoted` |
| Enforce capacity | ✅ | Row lock (`SELECT … FOR UPDATE`), capacity check and DB `CHECK seats_booked <= capacity`. Capacity can't be lowered below seats committed. Test: `test_capacity_enforced_and_hold_expiry`, `test_capacity_cannot_drop_below_booked` |
| Cancellation fees from the published policy | ✅ | `CancellationPolicy.tiers`, shown on Package detail, previewed before cancelling. Test: `test_cancellation_fee_follows_published_policy` |
| (extra) Unpaid reservations auto-cancel after the deadline | ✅ | Test: `test_unpaid_reservation_auto_cancels` |

## §4 Definition of a working system
| Requirement | Status | Where |
|---|---|---|
| Sign in | ✅ | JWT login with username or email. Test: `test_login_me_refresh_logout`, `test_login_with_email` |
| Create valid records | ✅ | Travelers, destinations, packages, departures, bookings and more |
| Complete workflow | ✅ | §2 above |
| View results on another screen | ✅ | Booking → Bookings list, Itineraries, Reports, Agent work queue, Supplier portal, Manifest |
| Same state after browser refresh | ✅ | Workflow state lives in the URL (`?hold=`, `?quote=`, `?booking=`) and the database; the session is re-checked via `/me` on load |

## §5 Mandatory features (UI · model · API · auth check · validation · success/error)
| Feature | UI (create/view/update · search list · status) | Model | API | Effect on related records |
|---|---|---|---|---|
| F01 Destination catalog | Discovery; Agent console › Destinations | `Destination` | `/destinations/` | Making a destination inactive unpublishes its packages. Its document list drives the booking checklist. |
| F02 Tour packages | Package detail; Agent console › Packages | `Package` | `/packages/` | Publishing needs an active destination. Packages with bookings can't be deleted. |
| F03 Availability management | Agent console › Availability (seat meter, manifest, cancel) | `Departure`, `SeatHold` | `/departures/`, `/holds/` | Cancelling a departure cancels and refunds its bookings and cancels supplier requests |
| F04 Traveler profiles | Travelers page; add during reserve | `Traveler` | `/travelers/` | The passport number pre-fills the document checklist. Travelers on active bookings can't be deleted. |
| F05 Booking requests | Booking wizard; Bookings › Bookings; booking detail with edit | `Booking` | `/bookings/` | Updates seats booked, documents, payments and reports |
| F06 Group reservations | 6+ seats: 10% discount and required group name; "Group" filter on Bookings | `Booking.is_group`, `group_name` | `/bookings/?is_group=true` | Discount applied to the quote; group count shown in reports |
| F07 Itinerary builder | Itineraries › Package plans (add, edit, remove items; publish) | `Itinerary`, `ItineraryItem` | `/itineraries/`, `/itinerary-items/` | The published plan is copied into each confirmed booking |
| F08 Supplier assignments | Agent console › Supplier assignments; Supplier portal (confirm or decline) | `Supplier`, `SupplierAssignment` | `/suppliers/`, `/supplier-assignments/` | Supplier count per departure; open requests in the work queue and reports |
| F09 Price quotes | Booking › Quote; **Bookings › Price quotes** (search, status filter, continue) | `Quote` | `/quotes/` | Accepted quote → booking; expired hold → expired quote |
| F10 Payment status simulation | Booking › Pay (success or decline); **Bookings › Payments** (search; filter by status, type, method) | `Payment` | `/bookings/{id}/pay/`, `/payments/` | Booking → confirmed and paid; refunds on cancellation; revenue in reports |
| F11 Cancellation handling | Cancel dialog with policy preview and fee; Bookings filter "Cancelled"; Admin › Cancellation policies | `Booking` fee and refund fields, `CancellationPolicy` | `/bookings/{id}/cancellation-quote/`, `/cancel/` | Seats released, refund payment created, itinerary cancelled, fees in reports |
| F12 Travel document checklist | Booking detail › Travel documents (submit, upload, review); **Bookings › Travel documents** (search, status and type filters) | `TravelDocument` | `/documents/`, `/documents/{id}/review/` | Document counts on bookings, the manifest, the work queue and reports |

## §6 Feature integration
| Requirement | Status |
|---|---|
| Changing a primary record updates related workflow, status, counts or reports | ✅ (see the "Effect" column above). Test: `test_deactivating_destination_unpublishes_packages`, `test_report_reflects_new_records` |
| Empty states | ✅ every list has a message and next action |
| Form errors | ✅ field-level messages from the API. Test: `test_field_level_validation` |
| Confirmation prompts for destructive actions | ✅ cancel booking, cancel departure, delete records, remove traveler or item, cancel supplier request |
| Permission-denied handling | ✅ "You don't have access" page, role-based menu, 403/404 messages |

## §7 Frontend screens (title · navigation · filters · forms · details · actions)
| Screen | Filters | Forms / actions |
|---|---|---|
| Discovery | search, trip type, price, sort, destination | select destination, open package |
| Package detail | departure picker, seat count, "booking for" (agents) | check seats, hold seats |
| Booking | Bookings, Quotes, Payments and Documents tabs, each with search and filters | reserve, pay, edit, cancel, submit documents |
| Agent console | search and filters on every tab | catalog CRUD, availability, manifest, supplier requests, work queue |
| Itinerary | search; trips or package plans | builder: add, edit and remove items, publish, print |
| Reports | **period (7, 30 or 90 days, custom), destination** | refresh; figures update to match the filters |

## §8 Database design
✅ The 10 required entities and 6 supporting tables. Foreign keys, unique constraints, check constraint, timestamps, status choices, ownership fields and indexes are all in place. See `docs/DATABASE.md` for the ER diagram, joins and state transitions. The migration is `core/migrations/0001_initial.py` and seed data comes from `seed_demo`.

## §9 API and architecture
✅ `/api/v1/` list, detail, create, update and status transitions; login, refresh and logout (blacklist); `/me`; role authorization; pagination (`page`, `page_size`); search, filter and ordering; a consistent error envelope; OpenAPI at `/api/docs/`, `/api/redoc/` and `/api/schema/` (`docs/openapi.yml`). See `docs/API.md`.

## §10 Deployment design
✅ Browser → Nginx (HTTPS via certbot) → Gunicorn/Django → PostgreSQL, with environment variables (`.env.example`), production settings, static files, migrations, `/api/v1/health/`, `deploy/deploy.sh`, systemd, cron, and an optional Docker Compose setup.

## §11 Security baseline
✅ Server-side permissions and per-owner data scoping (Test: `test_tenant_isolation`, `test_supplier_scope`, `test_traveler_cannot_change_catalog`); PBKDF2 hashed passwords (Test: `test_passwords_are_hashed`); validated input through the ORM; CORS allow-list; CSRF; secrets in env; `AuditLog`; uploads restricted to PDF/PNG/JPEG under 5 MB with magic-byte checks and no public `/media/`; fictional data only.

## §12 Acceptance scenarios
| Scenario | Test |
|---|---|
| Authorized traveler creates a valid record and sees it saved | `test_full_workflow`, `test_register_creates_traveler` |
| Search → package → seats → quote with visible status | `test_full_workflow` (+ browser run) |
| Invalid request rejected with field-level feedback | `test_field_level_validation` |
| No access to protected actions or another tenant's data | `test_tenant_isolation`, `test_supplier_scope`, `test_traveler_cannot_change_catalog`, `test_agent_books_on_behalf_of_traveler` |
| Search, filtering and pagination on saved records | `test_search_filter_pagination`, `test_quotes_and_payments_lists_are_scoped` |
| Report reflects new or updated records | `test_report_reflects_new_records`, `test_report_filters` |
| Runs from a clean setup via the README and migrations | README §3 or `start.bat` |

## §13 Submission package
| Item | Status |
|---|---|
| Git repository with React and Django code | ⏳ push to GitHub |
| README (prerequisites, env, install, migrate, seed, run, test, deploy) | ✅ `README.md` |
| Schema, migrations, sample data, API docs and examples | ✅ `docs/DATABASE.md`, `docs/API.md`, `docs/openapi.yml`, `seed_demo` |
| Screenshots of each module | ✅ `docs/screenshots/` |
| Walkthrough video | ⏳ record (10–15 min per the HR email) |
| Deployment URL; test credentials per role | ⏳ URL after VPS deploy · ✅ credentials in README §1 |
| Architecture diagram; known limitations | ✅ `README.md`, `docs/ARCHITECTURE.md`; README §7 |
