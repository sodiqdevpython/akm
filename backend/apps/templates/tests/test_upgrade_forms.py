"""`manage.py upgrade_forms` — e'lon qilingan yillik formaga yangi qatorni yangi versiya sifatida qo'shish.

Spetsifikatsiya: docs/templates-spec.md 7.1 (loyiha egasi, 2026-12-09: FOND «2.3 Majburiy nusxa»).
"""

from __future__ import annotations

import copy
import io
import json
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.core.models import AuditLog
from apps.templates.management.commands import upgrade_forms
from apps.templates.models import Template

pytestmark = pytest.mark.django_db

FIXTURE = Path(settings.BASE_DIR) / "fixtures" / "forms.json"


def codes(rows: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for node in rows:
        out.append(node["code"])
        out.extend(codes(node.get("children") or []))
    return out


def fond_children(t: Template, parent: str = "2") -> list[str]:
    node = next(n for n in t.rows if n["code"] == parent)
    return [c["code"] for c in node.get("children") or []]


@pytest.fixture
def old_fixture(tmp_path: Path) -> Path:
    """Majburiy nusxa qo'shilmasdan oldingi forms.json (VPS'dagi FOND v1 shunday)."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    fond = next(f for f in data["forms"] if f["code"] == "FOND")
    section = next(n for n in fond["rows"] if n["code"] == "2")
    section["children"] = [c for c in section["children"] if c["code"] != "2.3"]
    fond["disabledCells"] = [c for c in fond["disabledCells"] if not c.startswith("2.3/")]
    path = tmp_path / "forms-old.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def run(command: str, *args: str) -> str:
    out = io.StringIO()
    call_command(command, *args, stdout=out)
    return out.getvalue()


def test_yangi_bazada_fond_majburiy_nusxa_bilan_yaratiladi() -> None:
    run("seed_forms")
    fond = Template.objects.get(code="FOND")
    assert fond_children(fond) == ["2.1", "2.2", "2.3"]
    third = next(n for n in fond.rows if n["code"] == "2")["children"][2]
    assert third["label"] == "Majburiy nusxa"
    # faqat «Soni» ochiq — fayl, mablag' va boshqalar yopiq
    assert {"2.3/nomda", "2.3/nusxada", "2.3/komplekt", "2.3/mablag"} <= set(fond.disabled_cells)
    assert "2.3/soni" not in fond.disabled_cells
    assert "hammasi bor" in run("upgrade_forms")
    assert Template.objects.filter(code="FOND").count() == 1


def test_eski_fond_yangi_versiyaga_otadi(old_fixture: Path) -> None:
    run("seed_forms", "--file", str(old_fixture))
    v1 = Template.objects.get(code="FOND")
    assert fond_children(v1) == ["2.1", "2.2"]
    others = {t.code: (t.pk, t.number, t.status) for t in Template.objects.exclude(code="FOND")}

    output = run("upgrade_forms")
    assert "v1 -> v2" in output

    v1.refresh_from_db()
    v2 = Template.objects.get(code="FOND", status="published")
    assert (v1.status, v2.number, v2.family) == ("archived", 2, v1.family)
    assert fond_children(v2) == ["2.1", "2.2", "2.3"]
    assert {"2.3/nomda", "2.3/nusxada", "2.3/komplekt", "2.3/mablag"} <= set(v2.disabled_cells)
    # qolgan qatorlar o'zgarmagan, faqat bitta qator qo'shilgan
    assert [c for c in codes(v2.rows) if c != "2.3"] == codes(v1.rows)
    assert set(v2.disabled_cells) - set(v1.disabled_cells) == {"2.3/nomda", "2.3/nusxada", "2.3/komplekt", "2.3/mablag"}
    # boshqa formalarga tegilmagan
    assert {t.code: (t.pk, t.number, t.status) for t in Template.objects.exclude(code="FOND")} == others
    actions = list(AuditLog.objects.filter(object_type__icontains="template").values_list("action", flat=True))
    assert {"template.new_version", "template.upgrade", "template.archive", "template.publish"} <= set(actions)


def test_idempotent(old_fixture: Path) -> None:
    run("seed_forms", "--file", str(old_fixture))
    run("upgrade_forms")
    before = sorted(Template.objects.values_list("pk", "number", "status", "version"))
    assert "hammasi bor" in run("upgrade_forms")
    assert sorted(Template.objects.values_list("pk", "number", "status", "version")) == before


def test_konstruktordagi_ozgarishlar_saqlanadi(old_fixture: Path) -> None:
    """Amaldagi versiyada boshqaruvchi qo'shgan qator yo'qolmaydi — faqat yetishmagan qator qo'shiladi."""
    data = json.loads(old_fixture.read_text(encoding="utf-8"))
    fond = next(f for f in data["forms"] if f["code"] == "FOND")
    fond["rows"] = [*copy.deepcopy(fond["rows"]), {"code": "99", "label": "Boshqaruvchi qo'shgan qator"}]
    old_fixture.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    run("seed_forms", "--file", str(old_fixture))

    run("upgrade_forms")
    v2 = Template.objects.get(code="FOND", status="published")
    assert "99" in codes(v2.rows) and fond_children(v2) == ["2.1", "2.2", "2.3"]


def test_qoralama_bolsa_tegilmaydi(old_fixture: Path) -> None:
    run("seed_forms", "--file", str(old_fixture))
    v1 = Template.objects.get(code="FOND")
    from apps.templates import transitions

    draft, _ = transitions.new_version(upgrade_forms.NO_REQUEST, v1.pk)
    before = sorted(Template.objects.values_list("pk", "number", "status", "version"))
    assert "qoralama bor" in run("upgrade_forms")
    assert sorted(Template.objects.values_list("pk", "number", "status", "version")) == before
    draft.refresh_from_db()
    assert fond_children(draft) == ["2.1", "2.2"]


def test_forma_bazada_bolmasa_otkazib_yuboriladi() -> None:
    assert "o'tkazib yuborildi" in run("upgrade_forms")
    assert not Template.objects.exists()


def test_fayl_topilmasa_xato(tmp_path: Path) -> None:
    with pytest.raises(CommandError):
        run("upgrade_forms", "--file", str(tmp_path / "yoq.json"))
