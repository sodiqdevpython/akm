"""E'lonlarni hisobotlari bilan BUTUNLAY o'chirish (sinov ma'lumotlari uchun) — admin amali va `reset_test_data` buyrug'i.

O'chiriladi: e'lon, uning shakl bog'lanishlari, qamrovi (va qamrovdagi tashkilot/hudud bog'lanishlari), muddat
uzaytirishlari, hisobotlari va ularning yuborish nusxalari, holat tarixi, izohlari, fayl yozuvlari, asoslashlari.
Audit jurnali qoladi (o'chirish ham unga yoziladi). Diskdagi fayllar o'chirilmaydi.

Hisobotlar va tarix model darajasida o'chirishdan himoyalangan — bu himoya faqat shu yerda, to'g'ridan-to'g'ri SQL bilan
chetlab o'tiladi. Chaqiruvchi tranzaksiya ichida chaqiradi.
"""

from __future__ import annotations

from typing import Any

from django.db import connection

#: (jadval, qaysi ustun bo'yicha, nima) — o'chirish tartibi: avval bolalar
_SUB_CHILDREN = (
    "submissions_justification",
    "submissions_attachment",
    "submissions_cellcomment",
    "submissions_submissionevent",
    "submissions_submissionversion",
)


def purge_submissions(submission_ids: list[int]) -> dict[str, int]:
    """Berilgan hisobotlarni hamma bog'liq yozuvlari (nusxalar, tarix, izohlar, fayl yozuvlari, asoslashlar) bilan o'chiradi."""
    ids = [int(i) for i in submission_ids]
    if not ids:
        return {}
    deleted: dict[str, int] = {}
    with connection.cursor() as cursor:
        for table in _SUB_CHILDREN:
            cursor.execute(f"DELETE FROM {table} WHERE submission_id = ANY(%s)", [ids])  # nosec — jadval nomi kodda
            deleted[table] = cursor.rowcount
        cursor.execute("DELETE FROM submissions_submission WHERE id = ANY(%s)", [ids])
        deleted["submissions_submission"] = cursor.rowcount
    return deleted


def purge_campaigns(campaign_ids: list[int]) -> dict[str, int]:
    """Berilgan e'lonlarni hamma bog'liq yozuvlari bilan o'chiradi. Natija: jadval → o'chirilgan yozuvlar soni."""
    ids = [int(i) for i in campaign_ids]
    if not ids:
        return {}
    deleted: dict[str, int] = {}

    def run(table: str, sql: str, params: list[Any]) -> None:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            deleted[table] = deleted.get(table, 0) + cursor.rowcount

    subs = "SELECT id FROM submissions_submission WHERE campaign_id = ANY(%s)"
    for table in _SUB_CHILDREN:
        run(table, f"DELETE FROM {table} WHERE submission_id IN ({subs})", [ids])  # nosec — jadval nomi kodda
    run("submissions_submission", "DELETE FROM submissions_submission WHERE campaign_id = ANY(%s)", [ids])
    run("campaigns_deadlineextension", "DELETE FROM campaigns_deadlineextension WHERE campaign_id = ANY(%s)", [ids])
    run("campaigns_campaigntemplate", "DELETE FROM campaigns_campaigntemplate WHERE campaign_id = ANY(%s)", [ids])
    audiences = "SELECT id FROM campaigns_campaignaudience WHERE campaign_id = ANY(%s)"
    for table in ("campaigns_campaignaudience_regions", "campaigns_campaignaudience_organizations"):
        run(table, f"DELETE FROM {table} WHERE campaignaudience_id IN ({audiences})", [ids])  # nosec
    run("campaigns_campaignaudience", "DELETE FROM campaigns_campaignaudience WHERE campaign_id = ANY(%s)", [ids])
    run("campaigns_campaign", "DELETE FROM campaigns_campaign WHERE id = ANY(%s)", [ids])
    return deleted
