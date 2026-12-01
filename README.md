# OmniTourism — OmniTeckno Challenge 08

OmniTourism is a full-stack system for managing travel packages, itineraries and bookings. Travelers, travel agents, suppliers and admins share one branded React app, backed by a Django REST API and PostgreSQL and served through Nginx on Linux.

| Layer | Technology |
|---|---|
| Frontend | React 19 + Vite (hash routing, no UI framework), OmniTeckno brand system |
| Backend | Python 3.10+, Django 5.1, Django REST Framework, SimpleJWT, django-filter, drf-spectacular |
| Database | PostgreSQL 14+ |
| Web server | Nginx (TLS termination, static React build, reverse proxy to Gunicorn) |
| Deployment | Ubuntu VPS, systemd + Gunicorn, cron for hold expiry (Docker Compose optional) |

```mermaid
flowchart LR
  B[Browser · React SPA] -->|HTTPS| N[Nginx]
  N -->|/ static build| S[(frontend/dist)]
  N -->|/api/ /admin/| G[Gunicorn · Django REST API]
  G --> P[(PostgreSQL)]
  C[cron: expire_holds] --> G
```

More detail lives in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DATABASE.md`](docs/DATABASE.md) and [`docs/API.md`](docs/API.md). The section-by-section check against the challenge document is in [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md).

---

## Quick start (run from the ZIP on any computer)

**You need:** Python 3.10 or newer · Node.js 20+ · PostgreSQL 14+ · internet for the first run (it downloads packages).

1. **Create the database once.** In pgAdmin or `psql`, as the `postgres` user, run these two lines **one at a time** (they're also in `create-database.sql`):
   ```sql
   CREATE USER omnitourism WITH PASSWORD 'omnitourism' CREATEDB;
   CREATE DATABASE omnitourism OWNER omnitourism;
   ```
2. **Start everything.**
   - Windows: double-click **`start.bat`**
   - macOS / Linux: `bash start.sh`

   The first run takes 3–5 minutes. It creates the Python environment, `backend/.env`, the database tables and the demo data, then starts the API on **:8001** and the web app on **:5180**.
3. Open **http://localhost:5180** and sign in with a demo account from section 1 below.
4. Optional: run the 24 automated tests with `backend\venv\Scripts\python backend\manage.py test core --noinput` (on macOS or Linux, `backend/venv/bin/python backend/manage.py test core --noinput`).

---

## 1. Demo accounts (fictional)

The password for every account is `Omni@2026!`. You can change it with `DEMO_PASSWORD` before seeding.

| Role | Username | What they can do |
|---|---|---|
| Traveler | `traveler` (also `traveler2`) | Search, book, pay (simulated), manage their own travelers, documents and itineraries |
| Travel Agent | `agent` (also `agent2`) | Agent console: catalog, availability, all bookings, **booking on behalf of a traveler account**, document review, supplier assignments, reports |
| Supplier | `supplier` (Savannah Lodges), `supplier2` (Coastal Transfers) | Supplier portal: confirm or decline their own service requests |
| Admin | `admin` | Everything, plus users and roles, cancellation policies and the audit log |

## 2. End-to-end workflow (brief §2)

| Step | Screen | API | Database writes |
|---|---|---|---|
| 1. Search destination | Discovery | `GET /api/v1/destinations/?search=` | — |
| 2. Select package | Package detail | `GET /api/v1/packages/{id}/` | — |
| 3. Check seats | Package detail → seat meter | `GET /departures/{id}/availability/?seats=n`, `POST /holds/` | `SeatHold` (active, expires in 15 min) |
| 4. Quote | Booking › Quote | `POST /quotes/ {hold}` | `Quote` (price, group discount, tax) |
| 5. Reserve | Booking › Reserve | `POST /bookings/ {quote, traveler_ids, contact…}` | `Booking`, `TravelerBooking`, `TravelDocument` checklist; `Departure.seats_booked += n`; hold → converted |
| 6. Simulated payment | Booking › Pay | `POST /bookings/{id}/pay/ {method, outcome}` | `Payment` (succeeded/failed); booking → confirmed and paid |
| 7. Itinerary confirmation | Confirmation / Itinerary | done automatically by step 6 | `Itinerary` copied from the package template, with a confirmation code |

**Business rules**
- **Inventory is held temporarily.** A `SeatHold` reserves seats for `SEAT_HOLD_MINUTES` (default 15). When it expires the seats return to sale automatically.
- **Capacity is enforced.** Every hold or reserve locks the `Departure` row (`SELECT … FOR UPDATE`) and checks `booked + live holds + requested ≤ capacity`. A DB check constraint also guarantees `seats_booked ≤ capacity`.
- **Cancellation fees follow the published policy.** Each package links to a `CancellationPolicy` with day-based tiers. The fee preview (`GET /bookings/{id}/cancellation-quote/`) and the actual cancellation both use the same calculation. Unpaid reservations cancel for free. If the operator cancels a departure, every traveler gets a full refund.
- Unpaid reservations auto-cancel after `PAYMENT_DEADLINE_HOURS` and release their seats.
- Bookings of 6 seats or more are **group reservations**: they get a 10% discount and need a group name.

## 3. Run locally (development)

**Windows shortcut:** create the database once (`create-database.sql`, running each line separately in pgAdmin), then double-click **`start.bat`**. It sets up the Python environment, `.env`, migrations and demo data, starts the backend on :8001 and the frontend on :5180, and opens the browser.

To set it up by hand instead:

### Prerequisites
Python 3.10+, Node 20+, PostgreSQL 14+.

### Database
```bash
sudo -u postgres psql -c "CREATE USER omnitourism WITH PASSWORD 'omnitourism' CREATEDB;"
sudo -u postgres psql -c "CREATE DATABASE omnitourism OWNER omnitourism;"
```
On Windows, run the same SQL in pgAdmin or `psql -U postgres`.

### Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # Windows: copy .env.example .env
#  edit .env: DJANGO_DEBUG=true, POSTGRES_PASSWORD=omnitourism, DJANGO_SECRET_KEY=anything-long
python manage.py migrate
python manage.py seed_demo          # fictional demo data; add --reset to start over
python manage.py runserver          # http://127.0.0.1:8000/api/docs/
```

### Frontend
```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173  (proxies /api to :8000)
```

### Tests
```bash
cd backend
python manage.py test core          # 24 acceptance tests (brief §12)
```
The tests run against PostgreSQL, so the DB user needs the `CREATEDB` privilege. To run them without PostgreSQL, set `DB_ENGINE=sqlite`.

## 4. Environment variables

All variables are listed in `backend/.env.example`. The main ones are:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required when `DJANGO_DEBUG=false` (the app refuses to start without it) |
| `DJANGO_DEBUG` | `true` only for local development |
| `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS` | Your domain |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | Database connection |
| `SEAT_HOLD_MINUTES`, `PAYMENT_DEADLINE_HOURS`, `GROUP_MIN_SEATS`, `GROUP_DISCOUNT_PERCENT`, `TAX_PERCENT` | Business rules |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS`, `LOGIN_THROTTLE_RATE` | Auth |
| `VITE_API_BASE` (frontend) | Leave empty when Nginx serves the frontend and API on the same domain |

## 5. Deploy to a Linux VPS (Ubuntu 22.04/24.04)

1. Point your domain's DNS A record at the VPS.
2. Copy the project to the server, for example with `git clone <your-repo> ~/omnitourism`.
3. Run the setup script. It installs PostgreSQL, Nginx and Node; creates the database; installs the backend into a venv; migrates, collects static files and seeds; builds React; and installs the systemd, Nginx and cron configs:
   ```bash
   cd ~/omnitourism
   DOMAIN=omnitourism.example.com DB_PASS='a-strong-password' bash deploy/deploy.sh
   ```
4. Enable HTTPS:
   ```bash
   sudo apt-get install -y certbot python3-certbot-nginx
   sudo certbot --nginx -d omnitourism.example.com
   ```
5. Verify:
   ```bash
   curl https://omnitourism.example.com/api/v1/health/     # {"status":"ok","database":"ok",...}
   sudo systemctl status omnitourism
   sudo journalctl -u omnitourism -f
   ```

**Updating after a code change:** pull the code, then `rsync` it into `/var/www/omnitourism`, run `migrate` and `collectstatic`, run `npm run build`, and finish with `sudo systemctl restart omnitourism`.

Files in `deploy/`:
- `nginx.conf`: serves the static SPA, proxies `/api/` and `/admin/`, blocks direct access to `/media/` and sets security headers.
- `omnitourism.service`: runs Gunicorn under systemd.
- `omnitourism-expire.cron`: runs `manage.py expire_holds` every 5 minutes.

**Docker alternative (optional):** `docker compose up --build`, then open http://localhost:8080.

## 6. Security baseline (brief §11)
- **Server-side permissions.** Every endpoint checks the user's role. Querysets are filtered by owner, so travelers only ever see their own data and get a 404 for anyone else's. Suppliers only see their own assignments.
- Passwords are hashed with Django PBKDF2 and checked by the password validators. Login and registration are rate-limited.
- JWT access tokens are short-lived and refresh tokens rotate; logout blacklists the refresh token.
- Inputs are validated through DRF serializers and the ORM, so no raw SQL is built from user input. Errors come back in one consistent shape with field-level messages.
- CORS uses an allow-list. Tokens travel in the Authorization header rather than cookies; CSRF stays enabled for the Django admin.
- Secrets come only from environment variables, and `.env` is git-ignored.
- An `AuditLog` row is written for every create, update and state transition, recording the actor and IP.
- Document uploads are limited to PDF/PNG/JPEG under 5 MB, and the file's magic bytes are checked. Nginx never serves the uploads publicly.
- Payments are simulated and all seeded people, passports and payments are fictional.

## 7. Known limitations
- Payments are simulated by design: no gateway is involved and no card data is ever collected.
- Uploaded document files are stored and validated but there is no in-app viewer yet. Agents verify documents from the number and expiry date.
- Booked seats can't be moved between departures. To change dates, cancel (under the policy) and rebook.
- Prices are in USD only.
- Emails and notifications are out of scope; status changes show up in the UI and the audit log instead.
