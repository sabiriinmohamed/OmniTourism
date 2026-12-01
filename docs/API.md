# API reference (v1)

Base URL: `/api/v1/`. Interactive documentation is at `/api/docs/` (Swagger UI) and `/api/redoc/`, and the raw OpenAPI schema is at `/api/schema/` (also saved in `docs/openapi.yml`).

- **Auth**: send `Authorization: Bearer <access>` with every request.
- **Lists** are paginated: `?page=2&page_size=20`, and the response looks like `{count, next, previous, results}`.
- **Search, filter and sort**: `?search=`, the field filters listed below, and `?ordering=field` or `-field` for descending order.
- **Errors** always come back in this shape:

```json
{"error": {"code": "validation_error", "message": "Please correct the highlighted fields.",
           "fields": {"email": ["Enter a valid email address."]}, "status": 400}}
```

Error codes are `validation_error` (400), `not_authenticated` (401), `permission_denied` (403), `not_found` (404) and `throttled` (429). A 402 response means a simulated payment was declined.

## Endpoints

| Resource | Methods | Notes / filters |
|---|---|---|
| `health/` | GET | Public. Checks that the DB is reachable. |
| `auth/login/` · `auth/refresh/` · `auth/logout/` · `auth/register/` | POST | Login returns `{access, refresh, user}`. Logout blacklists the refresh token. |
| `me/` | GET, PATCH | The signed-in user's profile and role |
| `users/` | CRUD | Admin only. `role`, `is_active` |
| `customers/` | GET | Agent or admin: traveler accounts an agent can book for |
| `destinations/` | CRUD | Writes need agent or admin. `status`, `country`, `region` |
| `cancellation-policies/` | CRUD | Writes need admin |
| `packages/` | CRUD | `destination`, `status`, `category`, `base_price__lte/gte`, `duration_days__lte/gte`. The detail view includes departures and the itinerary. |
| `departures/` | CRUD + `availability` (GET), `cancel`, `manifest` | `package`, `status`, `start_date__gte/lte` |
| `travelers/` | CRUD | Scoped to the owner (agents and admins see all) |
| `holds/` | GET, POST + `release` | **Step 3**. Agents may send `on_behalf_of: <traveler user id>` to book into a customer's account |
| `quotes/` | GET, POST | **Step 4** |
| `bookings/` | GET, POST, PATCH + `pay`, `cancellation-quote`, `cancel`, `complete` | **Steps 5–7**. `status`, `payment_status`, `is_group`, `departure` |
| `payments/` | GET | Charges and refunds |
| `documents/` | GET, PATCH (multipart upload) + `review` | Review needs agent or admin |
| `itineraries/` · `itinerary-items/` | CRUD | `?template=true` for package plans, `false` for booking copies |
| `suppliers/` · `supplier-assignments/` | CRUD + `respond`, `cancel` | Suppliers only see their own records |
| `audit-logs/` | GET | Agent or admin |
| `reports/summary/` | GET | Figures scoped to the caller's role |

## Example session (curl)

```bash
API=https://omnitourism.example.com/api/v1
TOKEN=$(curl -s -X POST $API/auth/login/ -H 'Content-Type: application/json' \
  -d '{"username":"traveler","password":"Omni@2026!"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access"])')
H="Authorization: Bearer $TOKEN"

# 1. search destination
curl -s "$API/destinations/?search=mogadishu" -H "$H"
# 2. select package (shows departures + itinerary)
curl -s "$API/packages/3/" -H "$H"
# 3. check seats, then hold them
curl -s "$API/departures/9/availability/?seats=2" -H "$H"
curl -s -X POST $API/holds/ -H "$H" -H 'Content-Type: application/json' -d '{"departure": 9, "seats": 2}'
# 4. quote the hold
curl -s -X POST $API/quotes/ -H "$H" -H 'Content-Type: application/json' -d '{"hold": 7}'
# 5. reserve
curl -s -X POST $API/bookings/ -H "$H" -H 'Content-Type: application/json' \
  -d '{"quote": 7, "traveler_ids": [1, 2], "contact_name": "Hodan Yusuf", "contact_email": "hodan@mail.test"}'
# 6. simulated payment ("outcome": "fail" simulates a decline)
curl -s -X POST $API/bookings/8/pay/ -H "$H" -H 'Content-Type: application/json' -d '{"method": "mobile_money"}'
# 7. confirmed itinerary
curl -s "$API/itineraries/?template=false" -H "$H"
# cancellation preview and cancel
curl -s "$API/bookings/8/cancellation-quote/" -H "$H"
curl -s -X POST $API/bookings/8/cancel/ -H "$H" -H 'Content-Type: application/json' -d '{"reason": "Change of plans"}'
```

Example response from step 4:

```json
{"id": 7, "reference": "QT-3F9A12BC", "seats": 2, "unit_price": "780.00", "subtotal": "1560.00",
 "discount_percent": "0.00", "discount_amount": "0.00", "tax_amount": "78.00", "total": "1638.00",
 "valid_until": "2026-11-30T18:28:00Z", "status": "issued", "package_title": "Mogadishu Lido & Old Town"}
```
