# Database design

The database is PostgreSQL. Migrations live in `backend/core/migrations/` and seed data comes from `python manage.py seed_demo`.

```mermaid
erDiagram
  USER ||--o{ TRAVELER : owns
  USER ||--o| SUPPLIER : "portal login"
  USER ||--o{ SEAT_HOLD : places
  USER ||--o{ QUOTE : owns
  USER ||--o{ BOOKING : owns
  DESTINATION ||--o{ PACKAGE : offers
  CANCELLATION_POLICY ||--o{ PACKAGE : governs
  PACKAGE ||--o{ DEPARTURE : schedules
  PACKAGE ||--o{ ITINERARY : "template / booking copy"
  ITINERARY ||--o{ ITINERARY_ITEM : contains
  SUPPLIER ||--o{ ITINERARY_ITEM : delivers
  DEPARTURE ||--o{ SEAT_HOLD : "temporary inventory"
  DEPARTURE ||--o{ SUPPLIER_ASSIGNMENT : needs
  SUPPLIER ||--o{ SUPPLIER_ASSIGNMENT : receives
  DEPARTURE ||--o{ QUOTE : priced
  SEAT_HOLD ||--o| QUOTE : "priced as"
  QUOTE ||--|| BOOKING : "reserved as"
  DEPARTURE ||--o{ BOOKING : sells
  BOOKING ||--o{ TRAVELER_BOOKING : "has travelers"
  TRAVELER ||--o{ TRAVELER_BOOKING : "joins"
  BOOKING ||--o{ PAYMENT : "charges/refunds"
  BOOKING ||--o| ITINERARY : "confirmed copy"
  BOOKING ||--o{ TRAVEL_DOCUMENT : checklist
  TRAVELER ||--o{ TRAVEL_DOCUMENT : provides
```

## Entities

The brief requires Destination, Package, Departure, Traveler, Booking, TravelerBooking, Supplier, Itinerary, Quote and Payment. All of them are implemented, along with these supporting tables:

| Table | Purpose | Key constraints and indexes |
|---|---|---|
| `core_user` | Custom user with `role` (traveler/agent/supplier/admin) | `role` indexed |
| `core_destination` | F01 catalog; `required_documents` JSON drives F12 | unique (`name`,`country`); `status` and `country` indexed |
| `core_cancellationpolicy` | Published fee tiers `[{min_days, fee_percent}]` | `name` unique |
| `core_package` | F02 tour package | `code` unique; index (`destination`,`status`); FK PROTECT to destination and policy |
| `core_departure` | F03 dated inventory | unique (`package`,`start_date`); CHECK `seats_booked <= capacity` |
| `core_seathold` | Temporary seat hold | index (`departure`,`status`,`expires_at`) |
| `core_traveler` | F04 profiles owned by a user | unique (`owner`,`email`) |
| `core_quote` | F09 price quote | `reference` unique; OneToOne to hold |
| `core_booking` | F05/F06 booking request or group reservation | `reference` unique; OneToOne to quote; indexes (`owner`,`status`) and (`departure`,`status`) |
| `core_travelerbooking` | Join table between travelers and bookings (lead flag) | unique (`booking`,`traveler`) |
| `core_payment` | F10 simulated charge or refund | `reference` unique |
| `core_supplier` / `core_supplierassignment` | F08 | supplier `name` unique; unique (`departure`,`supplier`,`service_description`) |
| `core_itinerary` / `core_itineraryitem` | F07 template (booking NULL) or confirmed copy (booking set) | OneToOne booking |
| `core_traveldocument` | F12 checklist item | unique (`booking`,`traveler`,`doc_type`) |
| `core_auditlog` | Audit trail | `action`, `entity` and `created_at` indexed |

Every table has `created_at` and `updated_at` timestamps. Ownership is recorded through `owner`, `created_by`, `assigned_by` and `reviewed_by`.

## How records join

- **Availability** = `departure.capacity − departure.seats_booked − SUM(seathold.seats WHERE status='active' AND expires_at > now())`.
- **Who is on a booking**: `booking → travelerbooking → traveler`. The lead traveler has `is_lead = true`.
- **Departure manifest**: `departure → booking (not cancelled) → travelerbooking → traveler`, together with each booking's document summary.
- **Revenue reports**: `SUM(payment.amount)` grouped by `kind` (charge or refund), where `status='succeeded'`, joined to `booking → departure → package → destination`.
- **Supplier portal**: `supplierassignment WHERE supplier.user_id = me`.

## State transitions

All transitions happen in `core/services.py` inside a single transaction, with a row lock on the departure and an `AuditLog` record.

```
SeatHold:   active ──quote+reserve──▶ converted
               ├──timer──▶ expired           (seats return to sale)
               └──user──▶ released
Quote:      issued ──reserve──▶ accepted | ──hold expires──▶ expired | ──hold released──▶ cancelled
Booking:    reserved ──pay ok──▶ confirmed ──trip ends──▶ completed
               │  └─pay fail─▶ (stays reserved, Payment=failed)
               ├──deadline passes──▶ cancelled (auto, seats released, no fee)
               └──cancel──▶ cancelled (fee from policy tier, refund Payment, seats released, itinerary cancelled)
Itinerary:  template draft ⇄ published ;  booking copy: confirmed ──booking cancelled──▶ cancelled
Document:   missing ──submit──▶ submitted ──agent──▶ verified | rejected ──resubmit──▶ submitted
Assignment: requested ──supplier──▶ confirmed | declined ;  any ──agent / departure cancelled──▶ cancelled
Departure:  open ⇄ closed ;  ──cancel──▶ cancelled (all bookings refunded in full)
```

**Cancellation fee** = `total_amount × fee_percent(tier for days_before_departure)`, capped at the amount paid. **Refund** = `amount_paid − fee`.
