"""Windows Server uchun production WSGI server (waitress). Linux/Docker'da — gunicorn (Dockerfile).

    .venv\\Scripts\\python.exe serve_waitress.py

Windows xizmati sifatida `../deploy/windows/install.ps1` ishga tushiradi (NSSM, `AKM-Backend`). Sozlamalar `.env` dan
(`config/settings/base.py` o'qiydi); `DJANGO_SETTINGS_MODULE` standart — `config.settings.prod`.

Oldida Caddy (shu kompyuterda, 127.0.0.1) turadi: faqat undan kelgan `X-Forwarded-For` / `X-Forwarded-Proto`
sarlavhalariga ishoniladi — mijoz IP'si (kirish cheklovi, audit) va HTTPS to'g'ri aniqlanadi; boshqa manbadan kelgan
bunday sarlavhalar olib tashlanadi.
"""

from __future__ import annotations

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

from waitress import serve

from config.wsgi import application


def main() -> None:
    serve(
        application,
        listen=os.environ.get("AKM_LISTEN", "127.0.0.1:8000"),
        threads=int(os.environ.get("AKM_THREADS", "8")),
        trusted_proxy="127.0.0.1",
        trusted_proxy_count=1,
        trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"},
        clear_untrusted_proxy_headers=True,
        channel_timeout=120,
        max_request_body_size=25 * 1024 * 1024,
        ident="akm",
    )


if __name__ == "__main__":
    main()
