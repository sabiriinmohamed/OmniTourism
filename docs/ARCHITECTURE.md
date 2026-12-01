# Architecture

```mermaid
flowchart TB
  subgraph Client
    R[React SPA<br/>Discovery · Package · Booking · Agent console · Itinerary · Reports · Supplier · Admin]
  end
  subgraph VPS[Linux VPS]
    N[Nginx :443<br/>TLS · security headers · static build]
    G[Gunicorn :8000<br/>Django + DRF]
    PG[(PostgreSQL)]
    CR[cron · expire_holds]
  end
  R -- HTTPS JSON + JWT --> N
  N -- /api/, /admin/ --> G
  G --> PG
  CR --> G
```

## Backend layout (`backend/`)

| File | Responsibility |
|---|---|
| `config/settings.py` | Environment-driven settings, production hardening, DRF/JWT/OpenAPI config, business-rule knobs |
| `core/models.py` | Entities, constraints and indexes (see DATABASE.md) |
| `core/services.py` | **The whole business workflow**: holds, quotes, reserve, pay, itinerary confirmation, cancellation and departure cancellation. These are transactional, use row locks and are audited. |
| `core/serializers.py` | Validation with field-level messages; computed fields such as availability and document summaries |
| `core/views.py` | Thin viewsets: role-scoped querysets, actions that call services, reports |
| `core/permissions.py` | Role permission classes |
| `core/exceptions.py` | Consistent error envelope `{"error": {code, message, fields, status}}` |
| `core/management/commands/` | `seed_demo` (fictional data) and `expire_holds` (cron) |
| `core/tests.py` | 24 acceptance tests that mirror brief §12 |

## Frontend layout (`frontend/src/`)

| File | Responsibility |
|---|---|
| `api.js` | Fetch wrapper: JWT header, silent token refresh, error normalisation |
| `ui.jsx` | Design-system components: buttons, fields, badges, modal and confirm, pagination, search bar, tabs, toasts, the **seat meter**, the stepper and a countdown |
| `App.jsx` | Login and registration, branded shell, role-based navigation and route guards |
| `pages/*` | One file per module. `Crud.jsx` is a generic searchable, paginated table with create/edit forms, reused by the agent console and the admin area. |

Workflow state is kept in the URL (`#/book?hold=…`, `?quote=…`, `?booking=…`) and on the server, so a browser refresh always resumes from persisted data.

## Branding
- Colours come from the official logo: black `#000000`, Omni Blue `#00AEFF`, white. Deep Blue `#0072A8` is used for text and buttons on white so contrast stays at WCAG AA.
- Typography: **Sora** for headings and UI (a geometric face that matches the wordmark) and **Manrope** for body text.
- The logo's ring of eight shield shapes reappears as the seat-availability meter: booked seats are filled, held seats dashed, your own hold black, and free seats hollow.

## Requirement traceability

| Brief item | Where |
|---|---|
| F01 Destination catalog | `DestinationViewSet`; Discovery and Agent console › Destinations |
| F02 Tour packages | `PackageViewSet`; Package detail and Agent console › Packages |
| F03 Availability | `DepartureViewSet` (availability, cancel, manifest); Agent console › Availability |
| F04 Traveler profiles | `TravelerViewSet`; Travelers page and the inline add during reserve |
| F05 Booking requests | `BookingViewSet.create`; Bookings. Agents can book for a customer (`on_behalf_of`) |
| F06 Group reservations | Six or more seats: discount and group name; group filter on Bookings |
| F07 Itinerary builder | `ItineraryViewSet` and `ItineraryItemViewSet`; Itineraries |
| F08 Supplier assignments | `SupplierAssignmentViewSet` (respond, cancel); Agent console and Supplier portal |
| F09 Price quotes | `QuoteViewSet`; Booking › Quote |
| F10 Payment simulation | `BookingViewSet.pay`, `PaymentViewSet`; Booking › Pay and the Payments tab |
| F11 Cancellation handling | `cancellation-quote` and `cancel` actions; Cancel dialog with policy preview |
| F12 Travel document checklist | `TravelDocumentViewSet` (submit, review); Booking detail › Travel documents |
| Reports | `GET /reports/summary/`, scoped by role; Reports page and Agent work queue |
| OpenAPI | `/api/docs/` (Swagger), `/api/redoc/`, `/api/schema/` |
