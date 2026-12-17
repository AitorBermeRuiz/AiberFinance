from typing import Any

from fastapi.testclient import TestClient


def category_id(api: TestClient, name: str) -> int:
    found = {
        c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]
    }
    return int(found[name])


def cap_in(api: TestClient, month: str, category: str = "Ocio") -> int | None:
    rows = api.get("/api/budget", params={"month": month}).json()["categories"]
    cap: int | None = next(c for c in rows if c["category"] == category)["cap_cents"]
    return cap


def test_a_new_cap_changes_its_month_onwards_and_leaves_earlier_months(
    api: TestClient,
) -> None:
    answer = api.put(
        f"/api/categories/{category_id(api, 'Ocio')}/cap",
        json={"amount_cents": 20150, "from_month": "2026-09"},
    )

    assert answer.status_code == 200
    assert answer.json()["summary"] == "Tope de «Ocio» desde 2026-09: 201,50 €."
    assert [cap_in(api, m) for m in ("2026-08", "2026-09", "2026-11")] == [
        18340,
        20150,
        20150,
    ]


def test_setting_the_cap_of_the_same_month_again_replaces_it(api: TestClient) -> None:
    ocio = category_id(api, "Ocio")
    for cents in (20000, 21000):
        api.put(
            f"/api/categories/{ocio}/cap",
            json={"amount_cents": cents, "from_month": "2026-09"},
        )

    assert cap_in(api, "2026-10") == 21000


def test_an_income_category_has_no_cap(api: TestClient) -> None:
    answer = api.put(
        f"/api/categories/{category_id(api, 'Nómina')}/cap",
        json={"amount_cents": 100, "from_month": "2026-11"},
    )

    assert answer.status_code == 409


def test_a_cap_must_be_a_positive_amount_from_a_real_month(api: TestClient) -> None:
    path = f"/api/categories/{category_id(api, 'Ocio')}/cap"

    assert (
        api.put(path, json={"amount_cents": 0, "from_month": "2026-09"}).status_code
        == 422
    )
    assert (
        api.put(path, json={"amount_cents": 100, "from_month": "2026-13"}).status_code
        == 422
    )


def test_a_cap_change_can_be_undone_to_the_cap_it_replaced_or_to_none(
    api: TestClient,
) -> None:
    ocio = category_id(api, "Ocio")
    replaced = api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 20150, "from_month": "2020-01"},
    ).json()
    api.post(f"/api/changes/{replaced['change_id']}/undo")
    assert cap_in(api, "2026-11") == 18340

    added = api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 25000, "from_month": "2026-10"},
    ).json()
    api.post(f"/api/changes/{added['change_id']}/undo")
    assert cap_in(api, "2026-11") == 18340
    assert cap_in(api, "2026-10") == 18340


def test_a_flats_planned_cap_is_in_the_list_and_never_in_the_budget(
    api: TestClient,
) -> None:
    listed = {c["name"]: c for c in api.get("/api/categories").json()["categories"]}
    budget: dict[str, Any] = api.get("/api/budget", params={"month": "2026-11"}).json()

    assert listed["Piso"]["cap_cents"] == 30000
    assert "Piso" not in [c["category"] for c in budget["categories"]]


def test_a_cap_is_undone_after_the_cap_of_another_month_changed(
    api: TestClient,
) -> None:
    ocio = category_id(api, "Ocio")
    first = api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 20150, "from_month": "2026-09"},
    ).json()
    api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 21150, "from_month": "2026-10"},
    )

    assert api.post(f"/api/changes/{first['change_id']}/undo").status_code == 200
    assert cap_in(api, "2026-09") == 18340
    assert cap_in(api, "2026-10") == 21150


def test_a_cap_is_not_undone_after_the_same_month_was_set_again(
    api: TestClient,
) -> None:
    ocio = category_id(api, "Ocio")
    first = api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 20150, "from_month": "2026-09"},
    ).json()
    api.put(
        f"/api/categories/{ocio}/cap",
        json={"amount_cents": 21150, "from_month": "2026-09"},
    )

    assert api.post(f"/api/changes/{first['change_id']}/undo").status_code == 409
