"""ASGI kirish nuqtasi (hozircha ishlatilmaydi — real vaqt polling orqali)."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_asgi_application()
