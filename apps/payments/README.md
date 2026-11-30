# payments

**Purpose:** Desk cash/UPI/card receipts, manual UPI reference verification, and Razorpay Checkout + idempotent webhook settlement.

**Main service functions (`services.py` & `gateways.py`):**
- `collect_desk_fine_payment(...)` — records desk payment with unique `RCP-YYYYMMDD-XXXX` receipt
- `start_online_fine_payment(...)` / `record_checkout_callback(...)` / `process_razorpay_webhook(...)` — double-verified online settlement with `GatewayEvent` + unique `gateway_payment_id` idempotency
