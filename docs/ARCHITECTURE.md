# Architecture

## System Diagram

```
┌─────────────────────────────────────────────────────────┐
│                     Browser (User)                       │
│    Staff desk / Member phone / Admin desktop             │
└──────────────────────────┬──────────────────────────────┘
                           │ HTTP
┌──────────────────────────▼──────────────────────────────┐
│                   Django Application                     │
│                                                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐               │
│  │  URLs    │→ │  Views   │→ │ Services │→ Models → DB   │
│  │ (route)  │  │ (thin)   │  │ (rules)  │               │
│  └──────────┘  └──────────┘  └──────────┘               │
│                                                          │
│  Templates + HTMX + Bootstrap = the pages you see        │
│                                                          │
│  13 Apps: accounts, core, members, catalog, inventory,   │
│           circulation, reservations, fines, payments,    │
│           reading_room, notifications, reports, audit    │
└──────────────────────────┬──────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────┐
│              PostgreSQL 16 (one database)                │
│              23 tables, see DATA_MODEL.md                │
└─────────────────────────────────────────────────────────┘
```

## Request Flow (every feature follows this)

1. **URL** → `urls.py` maps the web address to a view function
2. **View** → `views.py` checks permissions, reads the form, calls a service
3. **Service** → `services.py` runs the business rules, reads/writes models
4. **Model** → `models.py` talks to PostgreSQL
5. **Template** → `templates/` renders the HTML page sent back

## Module Dependencies

```
accounts ← (everyone needs auth)
core     ← (everyone reads settings)
members  ← circulation, fines, payments, reservations, reading_room, notifications
catalog  ← inventory, circulation, reservations
inventory ← circulation, reading_room
circulation ← fines, reservations
fines    ← payments
audit    ← (called by everyone)
reports  → (reads from everyone, writes nothing)
```

## Key Design Rules

1. Business logic lives ONLY in `services.py` — views are thin
2. No hard deletes — use `is_active` or status fields
3. Wrap critical operations in `transaction.atomic()`
4. Audit log entries are written inside the same transaction
5. Rule values are snapshotted onto loans at issue time
