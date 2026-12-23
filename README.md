# SkyBound

Modern flight search and booking web app built with **FastAPI**, **PostgreSQL / SQLite**, and zero-dependency **HTML5 + Vanilla CSS + ES Modules**.

No Node.js build step, no Tailwind CDN, and no external image dependencies — just Python and one command to run or deploy anywhere.

## Highlights

- **Modern web standards**: Semantic HTML5, native `<dialog>` modals (with `closedby` light-dismiss fallback), native `popover` menus, View Transitions API navigation, History API deep links, `:user-invalid` post-interaction form validation, keyboard-accessible airport combobox, and automatic Light / Dark mode via `color-scheme` + `light-dark()`.
- **Security by default**: Strict Content-Security-Policy (`script-src 'self'`), zero `innerHTML` usage (XSS-safe DOM rendering), PBKDF2-SHA256 password hashing, HMAC-signed `HttpOnly; SameSite=Lax` session cookies (plus Bearer token support), server-side fare computation, live seat conflict checks, and security headers.
- **Modular FastAPI backend**: Cleanly split across `app/config.py`, `app/db.py`, `app/security.py`, `app/catalog.py`, `app/emailer.py`, `app/ics.py`, and `app/routes/`.
- **Real data flows**: Dynamic distance-based routes across 11 Indian airports, live occupied seat maps from booked reservations, individual booking cancellation, persistent price drop alerts, and server-side RFC 5545 `.ics` calendar downloads.
- **Cohesive local assets**: Optimized local travel photography under `static/images/` and inline SVG icons — fast LCP with zero broken external links.

## Local Quick Start (2 commands)

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`. By default SkyBound uses a local SQLite database (`skybound.db`) with zero setup.

To customize settings (e.g. `DEMO_MODE=true` to show OTP codes in the UI without SMTP, or a Postgres `DATABASE_URL`):

```bash
cp .env.example .env
```

## Deploy Anywhere

### Option 1: Render (Blueprint included)
1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repo — [`render.yaml`](render.yaml) configures Python 3.12, `SECRET_KEY`, `/health` checks, and `DEMO_MODE=true` automatically.
3. *(Recommended for permanent storage)* Set `DATABASE_URL` to a free PostgreSQL connection string (e.g. Neon, Supabase, or Render Postgres).
4. *(Optional for real email OTPs)* Set `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and set `DEMO_MODE=false`.

### Option 2: Railway
1. Connect this GitHub repo to a new Railway project — [`railway.json`](railway.json) builds the `Dockerfile` and wires `/health` automatically.
2. Optionally add a **PostgreSQL** service in Railway (`DATABASE_URL` is auto-detected, including `postgres://` URLs).

### Option 3: Docker / Docker Compose
Zero-config with persistent SQLite volume:
```bash
docker compose up --build
```
With PostgreSQL included:
```bash
docker compose --profile postgres up --build
```

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8000` | Port bound by Uvicorn |
| `ENVIRONMENT` | `development` | Set to `production` to enable `HSTS` and `__Host-` `Secure` cookies |
| `SECRET_KEY` | ephemeral | Secret for signing session tokens (`generateValue: true` on Render) |
| `DATABASE_URL` | unset | PostgreSQL connection URL (`postgres://` normalized automatically). Falls back to SQLite when unset |
| `SQLITE_PATH` | `./skybound.db` | File path for SQLite storage |
| `SMTP_HOST` / `SMTP_PORT` | `smtp.gmail.com` / `587` | Outbound SMTP server for OTP emails |
| `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | unset | SMTP credentials |
| `DEMO_MODE` | `false` (`true` in Blueprint/Compose) | When SMTP is unset, returns OTP in signup response so previews work |
| `CORS_ORIGINS` | unset | Comma-separated cross-origin allowlist (not needed for same-origin hosting) |

## API Endpoints

- `GET /health` — Lightweight liveness check (`?db=1` includes database ping)
- `GET /api/health` — Readiness check including DB engine
- `GET /api/airports` — Supported airports for autocomplete
- `GET /api/deals` — Curated deals with dynamically calculated fares
- `GET /api/flights?origin=DEL&dest=BOM&maxPrice=&minScore=&amenities=&airlines=&sort=` — Search, filter & sort
- `GET /api/flights/{id}?depDate=YYYY-MM-DD` — Flight details + live occupied seat map
- `GET /api/price-history?origin=DEL&dest=BOM` — 30-day fare trend points
- `POST /api/signup`, `POST /api/confirm`, `POST /api/login`, `POST /api/logout`, `GET /api/me` — Auth lifecycle
- `GET /api/bookings`, `POST /api/bookings`, `DELETE /api/bookings/{confCode}`, `DELETE /api/bookings` — Bookings
- `GET /api/bookings/{confCode}/ics` — RFC 5545 `.ics` calendar invite download
- `GET /api/alerts`, `POST /api/alerts`, `DELETE /api/alerts/{id}` — Price drop alerts

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
