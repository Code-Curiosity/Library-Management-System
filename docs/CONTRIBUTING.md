# Contributing

## How to Add a Feature

1. **Branch:** create a branch from `main` with a descriptive name
2. **Service first:** write the business rule in `services.py` with a test
3. **Model:** if a new table or column is needed, update `docs/DATA_MODEL.md` first, then add the model and make a migration
4. **View:** write a thin view that calls the service
5. **Template:** create or update the HTML template
6. **Test:** add tests in `tests/` that prove the rule works
7. **Docs:** update the app's `README.md` and `docs/LEARNING_NOTES.md`
8. **Pull Request:** describe what changed and why

## Code Style

- Simple and explicit. No metaprogramming, no deep inheritance
- Functions about 30 lines or fewer
- Clear full names (`calculate_overdue_fine`, not `calc`)
- Docstring saying what; comment saying why
- Business rules only in `services.py`. Views never contain rules

## Running Tests

```bash
# Docker
make test

# Local
pytest -v
```

## Before Pushing

```bash
make check        # Django system check
make test         # All tests pass
```
