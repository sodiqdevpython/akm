"""E'lon oldi tekshiruvi: `GET /api/templates/<id>/precheck`.

Spetsifikatsiya: docs/templates-spec.md — 4.8 (`engine.template_precheck()` natijasi: `{"issues", "errors", "warnings",
"ok"}`; kontekst — bazadagi barcha shakllar; ball sozlamalari — standart (seed); qoidalar bo'sh qiymatlarda ishga
tushirib ko'riladi — bajarilmagan qoida xato hisoblanadi).
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.templates.models import Template
from engine import template_precheck
from engine.seed import seed_scoring_settings

from .utils import (
    MISSING_ID,
    archive,
    assert_error,
    audit_actions,
    broken_rule,
    create_draft,
    create_published,
    fetch,
    precheck,
    save,
    url_of,
)

pytestmark = pytest.mark.django_db

CLEAN = {"issues": [], "errors": 0, "warnings": 0, "ok": True}


def messy_draft(manager: APIClient) -> dict[str, Any]:
    """Qoralama: 2 ta xato (bo'sh «kimlar to'ldiradi», yo'q qatorga havola) va 1 ta ogohlantirish (yo'q qatordagi yopiq katak)."""
    draft = create_draft(manager, "T1")
    return save(manager, draft, appliesTo=[], disabledCells=["9/a"], rules=[*draft["rules"], broken_rule("T1")])["template"]


def test_clean_template_is_ok(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    r = manager.get(url_of(draft["id"], "precheck"))
    assert r.status_code == 200, r.content
    assert r.json() == CLEAN


def test_precheck_shape_and_counts(manager: APIClient) -> None:
    template = messy_draft(manager)
    check = precheck(manager, template["id"])
    assert set(check) == {"issues", "errors", "warnings", "ok"}

    issues = check["issues"]
    for issue in issues:
        assert {"key", "level", "message", "target"} <= set(issue) <= {"key", "level", "message", "target", "ruleId"}
        assert issue["level"] in ("error", "warning")
        assert isinstance(issue["message"], str) and issue["message"]
        assert isinstance(issue["target"], dict)
    assert len({issue["key"] for issue in issues}) == len(issues)

    levels = [issue["level"] for issue in issues]
    assert check["errors"] == levels.count("error") == 2
    assert check["warnings"] == levels.count("warning") == 1
    assert check["ok"] is False


def test_only_warnings_is_still_ok(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    save(manager, draft, disabledCells=["9/a"])
    check = precheck(manager, draft["id"])
    assert (check["errors"], check["warnings"], check["ok"]) == (0, 1, True)
    assert [issue["level"] for issue in check["issues"]] == ["warning"]


def test_broken_rule_is_an_error_with_its_rule_id(manager: APIClient) -> None:
    draft = create_draft(manager, "T1")
    bad = broken_rule("T1", missing_row="404")
    save(manager, draft, rules=[*draft["rules"], bad])

    check = precheck(manager, draft["id"])
    (issue,) = [item for item in check["issues"] if item.get("ruleId") == bad["id"]]
    assert issue["level"] == "error"
    assert "404" in issue["message"]
    assert (check["errors"], check["ok"]) == (1, False)
    # to'g'ri yozilgan qoida haqida muammo yo'q
    assert [item for item in check["issues"] if item.get("ruleId") == "T1-R01"] == []


def test_rule_that_cannot_run_is_an_error(manager: APIClient) -> None:
    """Qoidalar bo'sh qiymatlarda ishga tushirib ko'riladi: tahlil qilinmaydigan ifoda — bajarilmagan qoida."""
    unparsable = {
        "id": "T1-R98",
        "type": "col_compare",
        "left": "a",
        "op": "<=",
        "right": "g.x +",
        "rows": "*",
        "severity": "error",
        "message": "A ustuni X dan oshmasligi kerak",
    }
    draft = create_draft(manager, "T1")
    save(manager, draft, rules=[unparsable])

    check = precheck(manager, draft["id"])
    of_rule = [item for item in check["issues"] if item.get("ruleId") == "T1-R98"]
    assert of_rule and all(item["level"] == "error" for item in of_rule)
    assert any(item["key"] == "rule:T1-R98:run" for item in of_rule)  # dvigatel qoidani bajara olmadi
    assert check["ok"] is False and check["errors"] == len(of_rule)


def test_context_is_every_template_in_the_database(manager: APIClient) -> None:
    """Jadvallararo havola: boshqa shakl bazada bo'lmasa — xato, paydo bo'lgach — toza."""
    cross = {
        "id": "T1-R02",
        "type": "cross_table",
        "left": "T1:1/a",
        "op": "==",
        "right": "T2:1/a",
        "severity": "error",
        "message": "T2 shakli bilan mos emas",
    }
    draft = create_draft(manager, "T1")
    save(manager, draft, rules=[*draft["rules"], cross])

    check = precheck(manager, draft["id"])
    assert check["ok"] is False
    assert any(item.get("ruleId") == "T1-R02" and "T2" in item["message"] for item in check["issues"])

    create_draft(manager, "T2")
    assert precheck(manager, draft["id"]) == CLEAN


def test_precheck_is_exactly_the_engine_result(manager: APIClient) -> None:
    template = messy_draft(manager)
    create_published(manager, "T2")
    row = Template.objects.get(pk=template["id"])
    expected = template_precheck(
        row.to_engine_dict(),
        templates=[other.to_engine_dict() for other in Template.objects.all()],
        settings=seed_scoring_settings(),
    )
    assert expected  # sinov ma'nosiz bo'lib qolmasin

    check = precheck(manager, template["id"])
    assert check["issues"] == expected
    assert check["errors"] == sum(1 for issue in expected if issue["level"] == "error")
    assert check["warnings"] == sum(1 for issue in expected if issue["level"] == "warning")


@pytest.mark.parametrize("status", ["published", "archived"])
def test_precheck_is_available_for_non_drafts(manager: APIClient, status: str) -> None:
    template = create_published(manager, "T1")
    if status == "archived":
        template = archive(manager, template["id"])
    assert precheck(manager, template["id"]) == CLEAN


def test_precheck_changes_nothing(manager: APIClient) -> None:
    template = messy_draft(manager)
    actions = audit_actions()
    assert precheck(manager, template["id"]) == precheck(manager, template["id"])
    assert fetch(manager, template["id"]) == template
    assert audit_actions() == actions


def test_precheck_of_a_missing_template_is_404(manager: APIClient) -> None:
    assert_error(manager.get(url_of(MISSING_ID, "precheck")), 404, "not_found")
