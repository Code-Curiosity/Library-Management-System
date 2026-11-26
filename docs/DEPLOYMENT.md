# Deployment

## Development (Docker)

```bash
docker compose up --build
```

## Production

See Memory/03-decisions-testing-and-hosting for full details.

**Recommended free stack:**
- Render free web service (Django)
- Neon free PostgreSQL
- GitHub Actions CI
- Razorpay test mode
- Cloudflare free DNS (if you have a domain)

## Environment Variables (Production)

Set these in Render (or your host's dashboard):

| Variable | Example |
|---|---|
| `SECRET_KEY` | (generate a random string) |
| `DEBUG` | `False` |
| `ALLOWED_HOSTS` | `your-app.onrender.com` |
| `DATABASE_URL` | `postgres://...` (from Neon) |
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| `RAZORPAY_KEY_ID` | (from Razorpay dashboard) |
| `RAZORPAY_KEY_SECRET` | (from Razorpay dashboard) |
| `RAZORPAY_WEBHOOK_SECRET` | (from Razorpay dashboard) |
