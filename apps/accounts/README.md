# accounts

**Purpose:** Email-based authentication, staff accounts, roles (Django Groups), permissions, and forced first-login password change.

**Main service functions (`services.py`):**
- `authenticate_user(request, email, password)` — authenticates with cache-based failed-login rate limiting
- `create_staff_account(...)` — creates `User` + `StaffProfile`, assigns role, emails invite link or returns one-time temp password
- `toggle_staff_active(user, acting_user)` — deactivates/reactivates without deleting
- `change_user_password(user, new_password)` — sets password and clears `must_change_password`
- `send_set_password_email(user, request)` / `get_user_from_token(uidb64, token)` — expiring one-time password links
- `create_or_update_role(name, permissions)` — manages Django Groups

**Called by:** `accounts/views.py`, `accounts/middleware.py`, and all other apps via `accounts.permissions` and `AUTH_USER_MODEL`.
