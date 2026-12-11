# Library Management System

A practical, role-based web application for running a real library—covering book cataloging, barcode copy tracking, desk issue/return/renewals, reading room check-ins, fines & receipts, reservations, member self-service, and reporting.

---

## Key Features

- **Role-Based Staff Access:** Separate permissions for **Admin**, **Librarian**, **Circulation Clerk**, **Cataloguer**, **Accountant**, and **Auditor**, plus custom roles.
- **Catalog & Barcodes:** Manage books, authors, and categories; auto-generate `LIB-XXXXXX` copy barcodes on creation or batch-add copies; print shelf/barcode labels; live HTMX search.
- **Flexible Borrowing Rules:** Configurable `LoanRule` matrix (**Member Type × Item Type**: General, Textbook, Reference). Rules are snapshotted onto each loan at issue time so later policy edits never break existing loans.
- **Fast Circulation Desk:** Issue and return by scanning or typing card/barcode shorthand (`1` → `MEM-0001`, `10` → `LIB-000010`), plus live Member and Available Barcode pickers. Blocks expired/suspended members, borrowing caps, unpaid fine limits, and copies currently in the Reading Room.
- **Reading Room:** Check in members or walk-in visitors with seat conflict detection + nearby seat suggestions, track in-room books (preventing external issue while in use), live search, and auto-redirect check-out receipts.
- **Fines, Deposits & Receipts:** Automatic late-fine calculation (`(days late - grace) × rate`, capped at book price), condition-based damage charges, refundable caution deposits, desk cash/UPI/card receipts, and optional Razorpay checkout.
- **Member Self-Service Portal:** Members sign in using email or **Member Number** (`MEM-XXXX`), view active loans, renew eligible books, place/cancel holds, see fines & receipts, and reset passwords via email.
- **Dashboard, CSV Reports & Audit Trail:** Live daily desk KPIs, formula-safe CSV exports (`overdue`, `collections`, `members`, `inventory`), and a read-only audit log of all staff/system actions.

---

## Tech Stack

- **Backend:** Python 3.12, Django 5
- **Database:** PostgreSQL 16 (production / Docker / CI) · SQLite (local development when `DATABASE_URL` is omitted)
- **Frontend:** Server-rendered Django templates, Bootstrap 5, HTMX
- **Email:** SMTP (SendGrid / standard SMTP) with console fallback in dev
- **Deployment & CI:** Docker, Gunicorn, WhiteNoise, GitHub Actions

---

## Quick Start (Local Development — No Docker)

```powershell
# 1. Open the Codebase folder
cd Codebase

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy environment config (uses SQLite automatically)
copy .env.example .env          # Windows (or: cp .env.example .env on Mac/Linux)

# 5. Apply migrations and load demo data (roles, rules, 15 books, 40 copies, staff & members)
python manage.py migrate
python manage.py seed_demo_data

# 6. Start the server
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

---

## Quick Start (Docker + PostgreSQL)

```bash
cd Codebase
cp .env.example .env
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml exec web python manage.py migrate
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
```

---

## Demo Accounts (Created by `seed_demo_data`)

Password for all demo accounts below is **`demo1234`** (for local testing only—do not seed demo accounts on a live production database):

| Role / Type | Login ID | Permissions / Access |
|---|---|---|
| **Admin** | `admin@library.com` | Full system access, settings, rules, staff & roles |
| **Librarian** | `librarian@library.com` | Catalog, inventory, circulation, members, holds, fines, reading room |
| **Circulation Clerk** | `clerk@library.com` | Issue/return/renew, members, reading room, fine collection |
| **Cataloguer** | `cataloguer@library.com` | Add/edit books, authors, categories, physical copies & labels |
| **Accountant** | `accountant@library.com` | Collect/waive fines, verify manual UPI, refund deposits |
| **Auditor** | `auditor@library.com` | Read-only audit log, member/fine views, reports |
| **Student Member** | `student@example.com` or `MEM-0001` | Member self-service portal |
| **Employee Member** | `employee@example.com` or `MEM-0002` | Member self-service portal |
| **Outsider Member** | `outsider@example.com` or `MEM-0003` | Member self-service portal |

---

## Environment Variables (`.env`)

| Variable | Description | Example |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` (local) or `config.settings.prod` (live) | `config.settings.prod` |
| `SECRET_KEY` | Long random key (50+ characters in production) | *(generate via Django)* |
| `DEBUG` | `True` locally, `False` in production | `False` |
| `ALLOWED_HOSTS` | Comma-separated hostnames | `your-app.onrender.com` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins (required in prod) | `https://your-app.onrender.com` |
| `DATABASE_URL` | PostgreSQL URL (omit locally to use SQLite) | `postgres://user:pass@host:5432/db` |
| `EMAIL_BACKEND` | `console.EmailBackend` (dev) or `smtp.EmailBackend` | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | SMTP server (e.g., SendGrid) | `smtp.sendgrid.net` |
| `EMAIL_PORT` | SMTP TLS port | `587` |
| `EMAIL_USE_TLS` | Enable TLS | `True` |
| `EMAIL_HOST_USER` | SMTP username (`apikey` for SendGrid) | `apikey` |
| `EMAIL_HOST_PASSWORD` | SMTP password / SendGrid API key | `SG....` |
| `DEFAULT_FROM_EMAIL` | Verified sender email address | `library@example.com` |
| `TZ` | Application timezone | `Asia/Kolkata` |

---

## Nightly Maintenance Job

Run once daily via cron / Render Cron Job / Windows Task Scheduler:

```bash
python manage.py nightly_jobs
```

This expires overdue memberships (`valid_until < today`), expires unclaimed ready holds and notifies the next member in queue, auto-marks severely overdue books as lost, and sends deduplicated `DUE_SOON` and `OVERDUE` email reminders.

---

## Running Tests & Quality Checks

```bash
# Run full test suite with coverage report
pytest -v --cov=apps --cov-report=term-missing --cov-fail-under=80

# Verify no pending migrations or production security warnings
python manage.py makemigrations --check --dry-run
DJANGO_SETTINGS_MODULE=config.settings.prod python manage.py check --deploy --fail-level WARNING
```

GitHub Actions (`.github/workflows/ci.yml`) runs these checks automatically against PostgreSQL 16 on every push and pull request to `main`.

---

## Project Layout

```text
Codebase/
├── config/                  # Django settings (base, dev, prod), root URLs, WSGI
├── apps/
│   ├── accounts/            # Custom User, staff accounts, roles & permissions
│   ├── core/                # Home dashboard, settings, seed & nightly commands
│   ├── members/             # Registration, cards, policies, deposits, Member Portal
│   ├── catalog/             # Books, authors, categories, HTMX catalog search
│   ├── inventory/           # Physical copies, barcodes, labels, damage records
│   ├── circulation/         # Loan rules, issue, return, renew, mark lost
│   ├── reservations/        # FIFO book hold queue and pickup expiry
│   ├── fines/               # Late/damage/lost fine logic & waivers
│   ├── payments/            # Cash desk receipts, manual UPI, optional Razorpay
│   ├── reading_room/        # Walk-in/member check-in, seat conflict check, receipts
│   ├── notifications/       # Email templates & deduplicated delivery logs
│   ├── reports/             # Live KPI metrics & formula-safe CSV exports
│   └── audit/               # Append-only audit trail
├── templates/               # Bootstrap 5 + HTMX templates
├── static/                  # Custom CSS & JS
├── Dockerfile               # Production container (WhiteNoise + Gunicorn)
├── docker-compose.prod.yml  # PostgreSQL + Gunicorn stack
└── .github/workflows/ci.yml # Automated CI checks
```
