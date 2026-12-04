"""Global ball sozlamalari — o'qish va yozishning YAGONA joyi (docs/campaigns-spec.md, 4-bo'lim).

Bazada bitta yozuv (`ScoringSettings`, `pk = 1`); yo'q bo'lsa birinchi murojaatda seed qiymatlari bilan yaratiladi.
Kim ishlatadi:
  • shakllarning e'lon oldi tekshiruvi — `services.default_settings()`;
  • e'lon (campaign) e'lon qilinganda — `current()` natijasi `scoring_snapshot` ga qotiriladi (keyingi o'zgarishlar
    e'lon qilingan e'lonlarga ta'sir qilmaydi);
  • `/api/settings/scoring` — o'qish (barcha rollar) va o'zgartirish (faqat boshqaruvchi).
"""

from __future__ import annotations

import copy
import json
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.request import Request

from apps.core import audit
from apps.core.exceptions import VersionConflict
from engine.jscompat import num_to_str, round3
from engine.scoring import DEFAULT_TEMPLATE_WEIGHT
from engine.seed import seed_scoring_settings

from .models import ScoringSettings, Template, TemplateStatus, _iso
from .serializers import ScoringSettingsWriteSerializer

#: sozlamalar obyektining kalitlari (frontend `ScoringSettings`, `updatedAt` siz)
KEYS: tuple[str, ...] = (
    "base",
    "severity",
    "perRuleCap",
    "emptyRequiredCell",
    "late",
    "returnedForRevision",
    "justification",
    "templateWeights",
    "qualityIndex",
)
_LIMIT_SECTIONS: dict[str, tuple[str, ...]] = {
    "emptyRequiredCell": ("penalty", "cap"),
    "late": ("perDay", "cap", "graceDays"),
    "returnedForRevision": ("penalty",),
}
QUALITY_TOLERANCE = 0.001


def _seed_data() -> dict[str, Any]:
    seed = seed_scoring_settings()
    return {key: seed[key] for key in KEYS}


def _plain(value: Any) -> Any:
    """Serializer natijasi (`OrderedDict` …) → oddiy JSON tuzilmasi (solishtirish va saqlash uchun)."""
    return json.loads(json.dumps(value))


def _row(*, lock: bool = False) -> ScoringSettings:
    """Yagona yozuv; yo'q bo'lsa seed qiymatlari bilan yaratadi. `lock` — tranzaksiya oxirigacha qulflab o'qiydi."""
    rows = ScoringSettings.objects.select_for_update() if lock else ScoringSettings.objects.all()
    row = rows.filter(pk=ScoringSettings.SINGLETON_PK).first()
    if row is None:
        try:
            with transaction.atomic():
                ScoringSettings.objects.create(pk=ScoringSettings.SINGLETON_PK, data=_seed_data())
        except IntegrityError:
            pass  # bir vaqtda boshqa so'rov yaratib ulgurgan
        row = rows.get(pk=ScoringSettings.SINGLETON_PK)
    return row


def as_dict(row: ScoringSettings) -> dict[str, Any]:
    """Dvigatelga va `scoring_snapshot` ga beriladigan ko'rinish: to'qqiz kalit + `updatedAt`."""
    return {**copy.deepcopy(row.data), "updatedAt": _iso(row.updated_at)}


def current() -> dict[str, Any]:
    """Joriy global sozlamalar (har chaqiruvda bazadan — sozlama o'zgarsa darhol ko'rinadi)."""
    return as_dict(_row())


def payload(row: ScoringSettings | None = None) -> dict[str, Any]:
    """API javobi: sozlamalar + `version` (optimistik qulf)."""
    row = row or _row()
    return {**as_dict(row), "version": row.version}


def add_missing_weights(weights: dict[str, Any]) -> dict[str, Any]:
    """Seed buyrug'i uchun: sozlamalarda YO'Q shakl vaznlarini qo'shadi (bor qiymatlarga tegmaydi). Qo'shilganlar qaytadi.
    Masalan seed'ga yangi shakl (J7) qo'shilganda — boshqaruvchi o'zgartirgan vaznlar saqlanib qoladi."""
    row = _row(lock=True)
    current_weights = dict(row.data.get("templateWeights") or {})
    added = {code: w for code, w in weights.items() if code not in current_weights}
    if not added:
        return {}
    row.data = {**row.data, "templateWeights": {**current_weights, **added}}
    row.save(update_fields=["data", "updated_at"])
    audit.record("settings.scoring_seed", obj=row, before={"templateWeights": current_weights}, after={"templateWeights": added})
    return added


def published_codes() -> list[str]:
    """E'lon qilingan shakllar kodlari (takrorsiz) — vaznlar yig'indisi shular bo'yicha tekshiriladi."""
    return sorted(set(Template.objects.filter(status=TemplateStatus.PUBLISHED).values_list("code", flat=True)))


def problems(s: dict[str, Any], codes: list[str]) -> dict[str, list[str]]:
    """Qiymat qoidalari — prototipdagi `settingsProblems` (frontend/services/scoringConfig.ts) bilan bir xil:
    manfiy qiymat yo'q, sifat indeksi ulushlari yig'indisi 1 (±0.001), e'lon qilingan shakllar vaznlari yig'indisi > 0.
    Natija: maydon nomi → xabarlar (bo'sh bo'lsa — muammo yo'q)."""
    out: dict[str, list[str]] = {}

    if any(item["penalty"] < 0 for item in s["severity"].values()):
        out["severity"] = ["Jiddiylik ayirmalari manfiy bo'lishi mumkin emas"]

    limits = "Cheklov va jarimalar manfiy bo'lishi mumkin emas"
    if s["perRuleCap"] < 0:
        out["perRuleCap"] = [limits]
    for section, keys in _LIMIT_SECTIONS.items():
        if any(s[section][key] < 0 for key in keys):
            out[section] = [limits]

    weights = s["templateWeights"]
    if any(w < 0 for w in weights.values()):
        out["templateWeights"] = ["Shakl vazni manfiy bo'lishi mumkin emas"]
    elif codes and sum(weights.get(code, DEFAULT_TEMPLATE_WEIGHT) for code in codes) <= 0:
        out["templateWeights"] = ["Shakllar vaznlari yig'indisi 0 dan katta bo'lishi kerak"]

    shares = [s["qualityIndex"][key] for key in ("completeness", "consistency", "timeliness")]
    if any(x < 0 for x in shares):
        out["qualityIndex"] = ["Sifat indeksi ulushlari manfiy bo'lishi mumkin emas"]
    else:
        total = sum(shares)
        if abs(total - 1) > QUALITY_TOLERANCE:
            out["qualityIndex"] = [f"Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak (hozir {num_to_str(round3(total))})"]
    return out


@transaction.atomic
def update(request: Request, data: Any) -> ScoringSettings:
    """`PUT /api/settings/scoring` — to'liq almashtirish. Tartib: tana (400) → `version` (409)."""
    body = ScoringSettingsWriteSerializer(data=data)
    body.is_valid(raise_exception=True)
    values = _plain(body.validated_data)
    version = values.pop("version")
    found = problems(values, published_codes())
    if found:
        raise serializers.ValidationError(found)

    row = _row(lock=True)
    if row.version != version:
        raise VersionConflict()
    changed = {key: values[key] for key in KEYS if row.data.get(key) != values[key]}
    if not changed:
        return row

    before = {key: row.data.get(key) for key in changed}
    row.data = {key: values[key] for key in KEYS}
    row.updated_by = request.user
    row.save_versioned(expected_version=version, update_fields=["data", "updated_by"])
    audit.record("settings.scoring_update", request=request, obj=row, before=before, after=changed)
    return row
