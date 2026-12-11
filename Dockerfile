FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

# Install runtime libs (libpq for PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (cached Docker layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY . .

# Build staticfiles manifest using a build-time placeholder SECRET_KEY
RUN SECRET_KEY=build-placeholder-key \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    python manage.py collectstatic --noinput

# Run as non-root user for production security
RUN sed -i 's/\r$//' /app/scripts/start_prod.sh \
    && chmod +x /app/scripts/start_prod.sh \
    && adduser --disabled-password --gecos "" appuser \
    && mkdir -p /app/media \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["/app/scripts/start_prod.sh"]
