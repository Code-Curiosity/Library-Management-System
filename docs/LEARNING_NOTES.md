# Learning Notes

Write 5 lines here after understanding each module. This is YOUR explanation, in your own words.

---

## Scaffold

- The project is a Django monolith with 13 apps in one repo.
- Settings are split: base.py (shared), dev.py (laptop), prod.py (live).
- Every app has the same layout: models → services → views → templates.
- Business rules always go in `services.py`, never in views.
- Docker runs PostgreSQL and Django together with one command.

---

(Add a section per module as you study it)
