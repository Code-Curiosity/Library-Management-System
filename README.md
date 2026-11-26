# Library Management System

A complete library management product for a real library. Staff run daily desk work (members, books, issue, return, fines). Members search and manage their own loans online. The admin controls policies and sees reports.

## Quick Start (Docker)

```bash
# 1. Clone the repo
git clone <your-repo-url>
cd Codebase

# 2. Copy environment file
cp .env.example .env

# 3. Build and start
docker compose up --build

# 4. In another terminal, run migrations and create admin
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser

# 5. Open http://localhost:8000
```

## Quick Start (Local, no Docker)

```bash
# 1. Create a virtual environment
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # Mac/Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment file
cp .env.example .env

# 4. Run migrations (uses SQLite by default without DATABASE_URL)
python manage.py migrate

# 5. Create admin user
python manage.py createsuperuser

# 6. Run the server
python manage.py runserver
```

## Stack

- **Backend:** Python 3.12, Django 5, PostgreSQL 16
- **Frontend:** Server-rendered templates, HTMX, Bootstrap 5
- **Payments:** Razorpay (UPI, cards, netbanking)
- **Deployment:** Docker, GitHub Actions CI

## Project Structure

```
Codebase/
├── manage.py                  # Django CLI
├── config/                    # Project-wide settings
│   ├── settings/
│   │   ├── base.py            # Shared settings
│   │   ├── dev.py             # Development overrides
│   │   └── prod.py            # Production overrides
│   ├── urls.py                # Root URL routing
│   └── wsgi.py                # WSGI entry point
├── apps/                      # 13 Django apps (one per module)
│   ├── accounts/              # Auth, staff, roles
│   ├── core/                  # Library-wide settings
│   ├── members/               # Member management
│   ├── catalog/               # Books, authors, categories
│   ├── inventory/             # Physical copies, barcodes
│   ├── circulation/           # Issue, return, renew
│   ├── reservations/          # Holds queue
│   ├── fines/                 # Fine calculation
│   ├── payments/              # Cash + Razorpay
│   ├── reading_room/          # Walk-in visitors
│   ├── notifications/         # Email alerts
│   ├── reports/               # Dashboard + CSV
│   └── audit/                 # Audit log
├── templates/                 # HTML templates
├── static/                    # CSS, JS, images
├── scripts/                   # Seed data, nightly jobs
├── docs/                      # Architecture and rules docs
├── Dockerfile                 # Container image
├── docker-compose.yml         # Dev environment
├── Makefile                   # Short commands
├── requirements.txt           # Python dependencies
└── .github/workflows/ci.yml   # CI pipeline
```

## Every App Follows the Same Layout

```
apps/<module>/
├── models.py        # Database tables
├── services.py      # ALL business rules (the important file)
├── views.py         # Thin: read request → call service → return page
├── forms.py         # Input validation
├── urls.py          # URL → view mapping
├── permissions.py   # Access control checks
├── admin.py         # Django admin config
├── tests/           # Automated tests
└── README.md        # Purpose and main functions
```

**Rule:** if you are looking for a business rule, the answer is always that module's `services.py`.

## Make Commands

| Command | What it does |
|---|---|
| `make up` | Start Docker containers |
| `make down` | Stop containers |
| `make migrate` | Run database migrations |
| `make test` | Run all tests |
| `make shell` | Django shell |
| `make seed` | Load demo data |
| `make check` | Django system check |

## Documentation

- `docs/ARCHITECTURE.md` — System design and module map
- `docs/BUSINESS_RULES.md` — All lending, fine, and payment rules
- `docs/DATA_MODEL.md` — Database tables and relationships
- `docs/DECISIONS.md` — Locked architectural decisions
- `docs/CONTRIBUTING.md` — How to add a feature
- `docs/LEARNING_NOTES.md` — Developer's understanding notes
- `docs/PROGRESS_LOG.md` — Daily build log

## Demo Logins (after seeding)

| Role | Email | Password |
|---|---|---|
| Admin | admin@library.com | (set during createsuperuser) |
| Librarian | librarian@library.com | demo1234 |
| Clerk | clerk@library.com | demo1234 |
| Student Member | student@example.com | demo1234 |

## License

(To be decided)
