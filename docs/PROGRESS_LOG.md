# Progress Log

Record what was built each session. Read this at the start of every session.

---

## Day 1 — Wed 25 Nov 2026

**Evening (scaffold):**
- [x] Created project structure: 13 apps, config, Docker, CI, docs

## Day 2 — Fri 27 Nov 2026

**Build (`accounts`):**
- [x] Custom `User` (email login, `must_change_password`) and `StaffProfile` models + initial migration
- [x] `ForcePasswordChangeMiddleware` (blocks access until first password is set)
- [x] `services.py` (rate-limited login, staff create/edit/deactivate, expiring set-password links, temp passwords, roles)
- [x] `permissions.py`, thin `views.py`, `forms.py`, `urls.py`, and 9 Bootstrap templates
- [x] 6/6 tests passing in `apps/accounts/tests/test_accounts.py`

**Build (`audit` + `core`):**
- [x] `audit.AuditLog` (append-only, indexed) + `record()` service + read-only UI/Admin
- [x] `core.Setting` (typed key-value config) + `ensure_default_settings()`, `get_setting()`, `update_setting()` (audited)

**Build (Full MVP — all 13 apps):**
- [x] `members`: `MemberTypePolicy` (Student caution money, Employee free, Outsider 6m/12m + deposit), `Member` (ID masked to last 4 digits), no-dues closure, printable card, Member Portal
- [x] `catalog` + `inventory`: `Author`, `Category`, `Book`, HTMX live search, `BookCopy` with auto barcodes, `DamageRecord`, printable barcode labels
- [x] `circulation`: 9-row `LoanRule`, `Loan` with rule snapshot & partial unique indexes, `issue_book`, `return_book`, `renew_loan`, `mark_loan_lost`
- [x] `fines` + `payments`: fine calculation formula, waiver, cash/desk receipts, Razorpay order/signature/idempotent webhook, manual UPI fallback
- [x] `reading_room`: free member check-in, paid walk-in day pass, in-library reference copy tracking
- [x] `reservations` + `notifications` + `reports`: FIFO hold queue, email templates + `dedupe_key`, dashboard metrics, 4 CSV exports
- [x] Management commands: `seed_demo_data` and `nightly_jobs`

---

(Add entries below as work progresses)
