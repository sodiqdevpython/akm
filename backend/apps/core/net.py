"""Tarmoq yordamchilari."""

from __future__ import annotations

import ipaddress
from typing import Any

from rest_framework.settings import api_settings


def client_ip(request: Any) -> str | None:
    """So'rov yuborgan mijozning IP manzili (kirish cheklovi va audit uchun).

    `X-Forwarded-For` ni mijoz o'zi yozishi mumkin, shuning uchun unga faqat oldimizda turgan ishonchli proksilar
    soni (`REST_FRAMEWORK["NUM_PROXIES"]`) qadar ishoniladi: 0 — umuman ishonilmaydi (`REMOTE_ADDR`), 1 — oxirgi
    yozuv (nginx qo'shgani) va h.k. DRF'ning `get_ident` qoidasi bilan bir xil."""
    meta = request.META
    address = meta.get("REMOTE_ADDR") or ""
    num_proxies = api_settings.NUM_PROXIES or 0
    if num_proxies > 0:
        forwarded = [part.strip() for part in (meta.get("HTTP_X_FORWARDED_FOR") or "").split(",") if part.strip()]
        if forwarded:
            address = forwarded[-min(num_proxies, len(forwarded))]
    try:
        return str(ipaddress.ip_address(address))
    except ValueError:
        return None
