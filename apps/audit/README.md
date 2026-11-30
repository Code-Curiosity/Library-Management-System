# audit

**Purpose:** Append-only audit trail of important actions across all modules.

**Main service functions (`services.py`):**
- `record(actor, action, entity_type, entity_id, summary, details=None, ip_address="")` — writes an AuditLog row; must be called inside the caller's `transaction.atomic()`
- `get_client_ip(request)` — extracts IP from request headers

**Called by:** `core`, `members`, `circulation`, `fines`, `payments`, `accounts`.
