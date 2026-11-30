# catalog

**Purpose:** Managed Authors, Categories, Book titles, and HTMX search-as-you-type.

**Main service functions (`services.py`):**
- `create_or_update_book(...)` — creates/edits a Book title with managed Authors (audited)
- `search_books(...)` — filters active books and annotates `total_copies` and `available_copies`
