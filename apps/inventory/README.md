# inventory

**Purpose:** Physical BookCopy objects with unique barcodes, shelf locations, condition tracking, and DamageRecord.

**Main service functions (`services.py`):**
- `add_copies(...)` — creates physical copies with sequential `LIB-XXXXXX` barcodes (audited)
- `update_copy_status(...)` — marks copies `IN_REPAIR` / `WITHDRAWN`
