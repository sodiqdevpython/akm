FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    GUNICORN_WORKERS=3

WORKDIR /app

COPY requirements/ requirements/
RUN pip install -r requirements/prod.txt

COPY . .

# konteyner root sifatida ishlamaydi; media (yuklangan fayllar) va staticfiles (admin CSS/JS) — volume'lar
RUN useradd --create-home --uid 1000 akm && mkdir -p /app/media /app/staticfiles && chown -R akm:akm /app
USER akm

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; r=urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4); sys.exit(0 if r.status==200 else 1)"
# --forwarded-allow-ips: X-Forwarded-Proto faqat ichki Docker tarmog'idagi proksidan (Caddy) qabul qilinadi
CMD ["sh", "-c", "exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS} --timeout 120 --access-logfile - --forwarded-allow-ips='*'"]
