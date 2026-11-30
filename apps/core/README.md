# core

**Purpose:** Library-wide editable settings (`Setting`) and the homepage.

**Main service functions (`services.py`):**
- `ensure_default_settings()` — creates launch settings with default values
- `get_setting(key, default=None)` — reads a setting and converts it to `int`, `Decimal`, `bool`, or `str`
- `update_setting(key, new_value, actor, ip_address="")` — validates, saves, and writes an `AuditLog` entry inside `transaction.atomic()`

**Called by:** `circulation`, `fines`, `reservations`, `reading_room`, `notifications`.
