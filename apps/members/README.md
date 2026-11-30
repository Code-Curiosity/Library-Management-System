# members

**Purpose:** Member registration, caution money / security deposits, 6m/12m Outsider plans, student revalidation, no-dues closure, and Member Portal.

**Main service functions (`services.py`):**
- `register_member(...)` — registers Student, Employee, or Outsider; masks ID proof to last 4 digits; records deposit/fee payments; optionally creates portal login
- `renew_outsider_membership(...)` — extends 6-month or 12-month Outsider validity
- `revalidate_student(...)` — extends Student academic-year validity
- `close_member(...)` — no-dues check, adjusts unpaid fines from deposit, refunds remainder, deactivates portal login
