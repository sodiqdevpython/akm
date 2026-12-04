"""Kechikish (`lateDays`) — 8-invariant.

Spetsifikatsiya: docs/submissions-spec.md — 5-bo'lim («Kechikish»: faqat BIRINCHI yuborishda, `engine.late_days(yuborilgan
vaqt, tashkilotning amaldagi muddati)` — Toshkent kalendar kunlarida; muddatdan keyin shu kunning o'zida ham 1 kun,
muddatgacha 0; uzaytirishlar hisobga olinadi; qayta yuborishda va keyingi uzaytirishda o'zgarmaydi; «Muddat o'tgan, lekin
e'lon hali yopilmagan bo'lsa yuborish mumkin»), 2.1 (`late_days`, `first_submitted_at`).

Soat `time_machine` bilan boshqariladi. Standart e'lon: ochilishi 2026-10-01 09:00, muddati 2026-10-18 18:00 (Toshkent).
Soat kunlab surilganda sessiya eskiradi — `move()` mijozlarni qayta kiritadi.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
import time_machine
from rest_framework.test import APIClient

import engine
from apps.core.tests.utils import do_login

from .utils import (
    DAY,
    DEADLINE,
    MANAGER_LOGIN,
    MINUTE,
    NOW,
    TASHKENT,
    World,
    clean_values,
    create_published,
    error_values,
    extend,
    fetch,
    force,
    only,
    parse_time,
    post_submit,
    save,
    stored,
    sub_id,
    submission_audit,
    submit,
)

pytestmark = pytest.mark.django_db

SECOND = timedelta(seconds=1)
HOUR = timedelta(hours=1)


@pytest.fixture(autouse=True)
def clock() -> Iterator[Any]:
    """Soat `NOW` (2026-10-10 12:00, Toshkent) da to'xtatilgan; mijozlar shu vaqtda tizimga kiradi."""
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


def move(clock: Any, moment: datetime, **clients: APIClient) -> None:
    """Soatni `moment` ga suradi va berilgan mijozlarni (`login=mijoz`) qayta kiritadi — eski sessiya eskirgan bo'ladi."""
    clock.move_to(moment, tick=False)
    for login, client in clients.items():
        r = do_login(client, login)
        assert r.status_code == 200, r.content


def tashkent(month: int, day: int, hour: int = 12, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, month, day, hour, minute, second, tzinfo=TASHKENT)


@pytest.fixture
def campaign(manager: APIClient, world: World) -> dict[str, Any]:
    """Standart sanali faol e'lon (J1): Kosonsoy va Chust uchun."""
    return create_published(manager, [world.j1], audience=only(world.tree.kosonsoy, world.tree.chust))


@pytest.fixture
def own(district_akm: APIClient, campaign: dict[str, Any], world: World) -> int:
    """Kosonsoyning to'ldirilgan (toza) qoralamasi."""
    pk = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, pk, clean_values())
    return pk


def submit_at(clock: Any, moment: datetime, client: APIClient, pk: int, login: str = "kosonsoy") -> dict[str, Any]:
    move(clock, moment, **{login: client})
    (body,) = submit(client, pk)
    return body


# ───────────── muddatgacha — 0 ─────────────


def test_muddatdan_oldin_yuborilsa_kechikish_nol(clock: Any, district_akm: APIClient, own: int) -> None:
    body = submit_at(clock, tashkent(10, 12, 9, 30), district_akm, own)
    assert body["lateDays"] == 0
    assert parse_time(body["firstSubmittedAt"]) == parse_time(body["submittedAt"]) == tashkent(10, 12, 9, 30)
    assert stored(own)["late_days"] == 0


def test_yuborilmaguncha_late_days_null(district_akm: APIClient, own: int) -> None:
    body = fetch(district_akm, own)
    assert (body["lateDays"], body["firstSubmittedAt"], body["submittedAt"]) == (None, None, None)


def test_aynan_muddat_paytida_yuborilsa_kechikish_nol(clock: Any, district_akm: APIClient, own: int) -> None:
    assert submit_at(clock, DEADLINE, district_akm, own)["lateDays"] == 0


def test_muddatdan_bir_soniya_oldin_nol(clock: Any, district_akm: APIClient, own: int) -> None:
    assert submit_at(clock, DEADLINE - SECOND, district_akm, own)["lateDays"] == 0


# ───────────── muddatdan keyin — Toshkent kalendar kunlari ─────────────


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (DEADLINE + SECOND, 1),  # muddatdan keyin shu kunning o'zida — baribir 1 kun
        (tashkent(10, 18, 23, 59, 59), 1),
        (tashkent(10, 19, 0, 0, 1), 1),  # ertasi kuni
        (tashkent(10, 19, 23, 59), 1),
        (tashkent(10, 20, 0, 0, 1), 2),
        (tashkent(10, 21, 9, 0), 3),  # 72 soat o'tmagan, lekin uchinchi kalendar kun
        (tashkent(10, 28, 18, 0), 10),
        (tashkent(11, 17, 8, 0), 30),
    ],
    ids=["1-soniya", "shu-kun-oxiri", "ertasi-tong", "ertasi-oxiri", "indin-tong", "uchinchi-kun", "10-kun", "30-kun"],
)
def test_kechikish_toshkent_kalendar_kunlarida(clock: Any, district_akm: APIClient, own: int, moment: datetime, expected: int) -> None:
    body = submit_at(clock, moment, district_akm, own)
    assert body["status"] == "submitted"  # muddat o'tgan, lekin e'lon yopilmagan — yuborish mumkin
    assert body["lateDays"] == expected
    assert body["lateDays"] == engine.late_days(parse_time(body["firstSubmittedAt"]), DEADLINE)
    assert stored(own)["late_days"] == expected


def test_kun_chegarasi_utc_emas_toshkent_boyicha(clock: Any, district_akm: APIClient, own: int) -> None:
    """2026-10-19 19:30 UTC — Toshkentda allaqachon 20-oktabr 00:30: UTC bo'yicha 1 kun bo'lardi, Toshkent bo'yicha — 2."""
    moment = datetime(2026, 10, 19, 19, 30, tzinfo=timezone.utc)
    assert moment.astimezone(TASHKENT).day == 20
    assert submit_at(clock, moment, district_akm, own)["lateDays"] == 2


def test_utc_boyicha_ertasi_kun_lekin_toshkentda_shu_kun(clock: Any, manager: APIClient, district_akm: APIClient, world: World) -> None:
    """Muddat Toshkent bo'yicha 20-oktabr 02:00 (UTC bo'yicha hali 19-oktabr); 20-oktabr 23:00 da yuborilsa — 1 kun, 2 emas."""
    deadline = tashkent(10, 20, 2, 0)
    campaign = create_published(manager, [world.j1], period="2026-Q2", audience=only(world.tree.kosonsoy), deadline=deadline.isoformat())
    pk = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, pk, clean_values())
    assert submit_at(clock, tashkent(10, 20, 23, 0), district_akm, pk)["lateDays"] == 1


def test_kech_yuborish_shakl_balini_kamaytirmaydi(clock: Any, district_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    """Kechikish jarimasi shakl baliga emas — e'lon baliga qo'llanadi (4.10)."""
    pk = sub_id(campaign, world.tree.kosonsoy, world.j1)
    save(district_akm, pk, error_values())
    body = submit_at(clock, tashkent(10, 23), district_akm, pk)
    assert (body["lateDays"], body["frozenScore"], body["score"]["total"]) == (5, 95, 95)


def test_kechikish_auditda(clock: Any, district_akm: APIClient, own: int) -> None:
    submit_at(clock, tashkent(10, 20, 10), district_akm, own)
    entry = submission_audit(own)[-1]
    assert (entry.action, entry.after["lateDays"]) == ("submission.submit", 2)


# ───────────── uzaytirishlar hisobga olinadi ─────────────


def test_umumiy_uzaytirish_hisobga_olinadi(
    clock: Any, manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    extend(manager, campaign["id"], None, DEADLINE + 7 * DAY)
    body = submit_at(clock, tashkent(10, 22), district_akm, own)
    assert body["lateDays"] == 0
    assert parse_time(body["deadline"]) == DEADLINE + 7 * DAY


def test_umumiy_uzaytirilgan_muddatdan_keyin_kechikish_yangi_muddatdan(
    clock: Any, manager: APIClient, district_akm: APIClient, campaign: dict[str, Any], own: int
) -> None:
    extend(manager, campaign["id"], None, DEADLINE + 7 * DAY)  # 25-oktabr 18:00
    assert submit_at(clock, tashkent(10, 27, 9), district_akm, own)["lateDays"] == 2


def test_alohida_uzaytirish_faqat_shu_tashkilot_uchun(
    clock: Any, manager: APIClient, district_akm: APIClient, neighbour_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    chust = sub_id(campaign, world.tree.chust, world.j1)
    save(neighbour_akm, chust, clean_values())
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 4 * DAY)  # Kosonsoyga 22-oktabrgacha

    moment = tashkent(10, 20, 15)
    assert submit_at(clock, moment, district_akm, own)["lateDays"] == 0  # o'z muddati ichida
    late = submit_at(clock, moment + MINUTE, neighbour_akm, chust, login="chust")
    assert late["lateDays"] == 2  # Chust uchun umumiy muddat amal qiladi
    assert parse_time(late["deadline"]) == DEADLINE


def test_alohida_uzaytirilgan_muddatdan_keyin_kechikish_shu_muddatdan(
    clock: Any, manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, DEADLINE + 4 * DAY)  # 22-oktabr 18:00
    body = submit_at(clock, tashkent(10, 23, 8), district_akm, own)
    assert body["lateDays"] == 1  # umumiy muddatdan 5 kun, o'z muddatidan — 1 kun
    assert body["lateDays"] == engine.late_days(tashkent(10, 23, 8), DEADLINE + 4 * DAY)


def test_muddat_otgandan_keyin_berilgan_uzaytirish_ham_hisobga_olinadi(
    clock: Any, manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    move(clock, tashkent(10, 20, 9), **{MANAGER_LOGIN: manager})
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, tashkent(10, 21, 18))
    assert submit_at(clock, tashkent(10, 20, 10), district_akm, own)["lateDays"] == 0


# ───────────── qayta yuborish — kechikish o'zgarmaydi ─────────────


def test_qayta_yuborishda_kechikish_ozgarmaydi(clock: Any, district_akm: APIClient, own: int) -> None:
    """Qaytarilib qayta yuborish kechikish emas: `lateDays` va `firstSubmittedAt` birinchi yuborishdagi bo'lib qoladi."""
    first = submit_at(clock, tashkent(10, 20, 10), district_akm, own)
    assert first["lateDays"] == 2

    force(own, "returned", return_count=1)
    second = submit_at(clock, tashkent(10, 27, 16), district_akm, own)
    assert second["status"] == "submitted"
    assert second["lateDays"] == 2  # 9 emas
    assert second["firstSubmittedAt"] == first["firstSubmittedAt"]
    assert parse_time(second["submittedAt"]) == tashkent(10, 27, 16)
    assert [entry.after["lateDays"] for entry in submission_audit(own) if entry.action == "submission.submit"] == [2, 2]


def test_oz_vaqtida_yuborilgan_hisobot_muddatdan_keyin_qayta_yuborilsa_ham_nol(clock: Any, district_akm: APIClient, own: int) -> None:
    first = submit_at(clock, tashkent(10, 15), district_akm, own)
    assert first["lateDays"] == 0
    force(own, "returned", return_count=1)
    second = submit_at(clock, tashkent(10, 30), district_akm, own)
    assert (second["lateDays"], second["firstSubmittedAt"]) == (0, first["firstSubmittedAt"])


def test_birinchi_yuborishdan_keyingi_uzaytirish_kechikishni_qayta_hisoblamaydi(
    clock: Any, manager: APIClient, district_akm: APIClient, world: World, campaign: dict[str, Any], own: int
) -> None:
    first = submit_at(clock, tashkent(10, 20, 10), district_akm, own)
    assert first["lateDays"] == 2

    move(clock, tashkent(10, 20, 11), **{MANAGER_LOGIN: manager})
    extend(manager, campaign["id"], None, tashkent(10, 30, 18))  # endi muddat ancha keyin
    extend(manager, campaign["id"], world.tree.kosonsoy.pk, tashkent(11, 5, 18))
    assert stored(own)["late_days"] == 2

    force(own, "returned", return_count=1)
    second = submit_at(clock, tashkent(10, 21, 9), district_akm, own)
    assert second["lateDays"] == 2
    assert parse_time(second["deadline"]) == tashkent(11, 5, 18)


def test_rad_etilgan_yuborish_kechikishni_yozmaydi(clock: Any, district_akm: APIClient, world: World, campaign: dict[str, Any]) -> None:
    pk = sub_id(campaign, world.tree.kosonsoy, world.j1)  # bo'sh hisobot
    move(clock, tashkent(10, 20), kosonsoy=district_akm)
    assert post_submit(district_akm, [pk]).status_code == 409
    record = stored(pk)
    assert (record["late_days"], record["first_submitted_at"], record["submitted_at"]) == (None, None, None)

    # tuzatib, keyinroq yuborilganda kechikish haqiqiy (birinchi muvaffaqiyatli) yuborish vaqtidan
    save(district_akm, pk, clean_values())
    assert submit_at(clock, tashkent(10, 22), district_akm, pk)["lateDays"] == 4


def test_qayta_ochilgan_hisobot_birinchi_marta_yuborilganda_kechikish_hisoblanadi(clock: Any, district_akm: APIClient, own: int) -> None:
    """`missed → not_started` bo'lib qayta ochilgan (hali hech qachon yuborilmagan) hisobot — birinchi yuborish qoidasi bo'yicha."""
    force(own, "not_started")
    assert stored(own)["first_submitted_at"] is None
    assert submit_at(clock, tashkent(10, 19, 9) + HOUR, district_akm, own)["lateDays"] == 1
