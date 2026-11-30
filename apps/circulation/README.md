# circulation

**Purpose:** Lending rules (`LoanRule`), issuing, returning, renewing, and marking books lost.

**Main service functions (`services.py`):**
- `issue_book(...)` — locks copy row, verifies all eligibility/rule/wait checks, snapshots `LoanRule` onto `Loan`, creates `Loan`, updates copy status, audits
- `return_book(...)` — computes overdue fine from loan snapshot, logs `DamageRecord` if condition worsened, assigns returned copy to next waiting reservation
- `renew_loan(...)` — extends due date if within renewal cap, not overdue, not blocked, and no hold exists
- `mark_loan_lost(...)` — closes loan, marks copy `LOST`, charges book price + processing fee
