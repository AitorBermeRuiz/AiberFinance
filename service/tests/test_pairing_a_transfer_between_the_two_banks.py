"""A transfer between the owner's two banks is one transfer, whichever statement is
uploaded first and whatever the line that does not name the owner says (ADR 0003): its
two lines are its two sides, and neither spends nor touches Inversiones."""

import sqlite3
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest
from caixabank_files import caixabank_account_file
from conftest import Clock, FakeAI, demo_app, openbank_account_file, upload
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
Json = dict[str, Any]
OWNER = "Carla Ejemplo Pérez"
# What CaixaBank's line says of the account the money went to: the name the owner gave
# it, or the number of a scheduled transfer.
NAMED = ("Traspaso", "Carla Openbank")
NUMBERED = ("Transf. periodica", "000123456789")


@pytest.fixture
def api(store_path: Path, ai: FakeAI, clock: Clock) -> Iterator[TestClient]:
    with TestClient(demo_app(store_path, ai, clock, owner_name=OWNER)) as client:
        yield client


def uploaded(api: TestClient, name: str, content: bytes) -> Json:
    (file,) = upload(api, (name, content)).json()["files"]
    assert file["outcome"] == "imported", file
    return dict(file)


def openbank(api: TestClient, *lines: tuple[int, str]) -> Json:
    """Openbank's statement with a line for each (day of November, amount), all of them
    naming the owner: received when the amount is positive, else made."""
    return uploaded(
        api,
        "openbank.xls",
        openbank_account_file(
            *(
                (
                    f"{day:02}/11/2026",
                    f"{day:02}/11/2026",
                    f"TRANSFERENCIA INMEDIATA A FAVOR DE {OWNER} CONCEPTO ahorro"
                    if amount.startswith("-")
                    else f"TRANSFERENCIA DE {OWNER}, CONCEPTO Traspaso",
                    amount,
                    f"{900 + position},00",
                )
                for position, (day, amount) in enumerate(lines)
            )
        ),
    )


def caixabank(
    api: TestClient, *lines: tuple[int, float], text: tuple[str, str] = NAMED
) -> Json:
    """CaixaBank's statement with a line for each (day of November, amount), none of
    them naming the owner."""
    return uploaded(
        api,
        "caixabank.xls",
        caixabank_account_file(
            *(
                (date(2026, 11, day), *text, amount, 50.0 + position)
                for position, (day, amount) in enumerate(lines)
            )
        ),
    )


def movement(api: TestClient, movement_id: int) -> Json:
    return dict(api.get(f"/api/movements/{movement_id}").json())


def balance(api: TestClient, account: str) -> int:
    (found,) = [
        a for a in api.get("/api/accounts").json()["accounts"] if a["name"] == account
    ]
    return int(found["balance_cents"])


def everything(api: TestClient) -> list[Any]:
    """What the screens show of the money: undoing an upload gives it back."""
    listed = api.get("/api/movements", params={"month": "2026-11"}).json()
    return [
        listed,
        [movement(api, m["id"]) for m in listed],
        api.get("/api/accounts").json(),
        api.get("/api/inbox").json(),
        api.get("/api/budget", params={"month": "2026-11"}).json(),
    ]


def spent(api: TestClient) -> int:
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    return int(budget["personal"]["spent_cents"])


def assert_one_transfer(api: TestClient, side: int, other: int) -> None:
    one, two = movement(api, side), movement(api, other)
    assert (one["transfer"]["pair_id"], two["transfer"]["pair_id"]) == (other, side)
    assert (one["status"], two["status"]) == ("confirmed", "confirmed")
    assert one["splits"] == two["splits"] == []


def assert_with_inversiones(api: TestClient, movement_id: int) -> None:
    made = movement(api, movement_id)
    assert made["transfer"]["other_account"] == "Inversiones"
    assert made["status"] == "pending"


@pytest.mark.parametrize("text", [NAMED, NUMBERED])
@pytest.mark.parametrize("openbank_first", [True, False])
@pytest.mark.parametrize("sent", [True, False])
def test_the_two_statements_in_either_order_bring_one_confirmed_transfer(
    api: TestClient, text: tuple[str, str], openbank_first: bool, sent: bool
) -> None:
    """sent: from CaixaBank to Openbank, else the other way."""
    savings = balance(api, "Inversiones")
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, (5, "138,00" if sent else "-138,00")),
        lambda: caixabank(api, (3, -138.0 if sent else 138.0), text=text),
    ]
    if not openbank_first:
        uploads.reverse()

    (side,), (other,) = [send()["movements_created"] for send in uploads]

    assert_one_transfer(api, side, other)
    assert balance(api, "Inversiones") == savings
    assert spent(api) == 0
    assert api.get("/api/inbox").json()["count"] == 0


def test_the_side_that_does_not_name_the_owner_says_why_it_is_a_transfer(
    api: TestClient,
) -> None:
    openbank(api, (5, "138,00"))
    (made,) = caixabank(api, (5, -138.0))["movements_created"]

    assert movement(api, made)["proposal"]["reason"] == (
        "Es el otro lado de una transferencia tuya que el extracto de Openbank nombra."
    )


@pytest.mark.parametrize(
    "line", [(9, -138.0), (5, -137.0), (5, 138.0)], ids=["late", "amount", "direction"]
)
def test_savings_with_no_line_of_theirs_in_the_other_bank_stay_with_inversiones(
    api: TestClient, line: tuple[int, float]
) -> None:
    savings = balance(api, "Inversiones")
    (named,) = openbank(api, (5, "138,00"))["movements_created"]

    (other,) = caixabank(api, line)["movements_created"]

    assert_with_inversiones(api, named)
    assert movement(api, other)["transfer"] is None
    assert balance(api, "Inversiones") == savings - 13800


@pytest.mark.parametrize("named_first", [True, False])
@pytest.mark.parametrize(
    ("text", "amount"),
    [
        (("RECIBO LUZ EJEMPLO", "0000 LUZ EJEMPLO"), -138.0),
        (("PRES.0000", ""), -138.0),
        (("CUOTA AGRUPADA EJEMPLO 01-11-2026", "Recibo de Seguros Ejemplo"), -138.0),
        (("NOMINA TRF", "0000-Empresa Ejemplo"), 138.0),
        (("Bizum enviado", "Ana López G."), -138.0),
        (("Cena", "BIZUM A: Ana López G."), -138.0),
    ],
    ids=["receipt", "loan", "grouped receipt", "payroll", "bizum", "bizum second"],
)
def test_a_caixabank_line_that_says_it_is_something_else_is_no_side(
    api: TestClient, named_first: bool, text: tuple[str, str], amount: float
) -> None:
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, (5, "138,00" if amount < 0 else "-138,00")),
        lambda: caixabank(api, (5, amount), text=text),
    ]
    if not named_first:
        uploads.reverse()

    made = [m for send in uploads for m in send()["movements_created"]]

    named, other = made if named_first else made[::-1]
    assert_with_inversiones(api, named)
    assert movement(api, other)["transfer"] is None


@pytest.mark.parametrize("named_first", [True, False])
@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("BIZUM A FAVOR DE ANA L G CONCEPTO: cena", "-138,00"),
        ("BIZUM DE ANA L G CONCEPTO cena", "138,00"),
        ("RECIBO LUZ EJEMPLO Nº RECIBO 0000 REF. MANDATO 0000", "-138,00"),
        ("COMPRA BIZUM TIENDA EJEMPLO 2026-11-05 PEDIDO 0000", "-138,00"),
        ("DISPOSICION EN CAJERO EJEMPLO", "-138,00"),
    ],
    ids=["bizum sent", "bizum received", "receipt", "bizum purchase", "cash"],
)
def test_an_openbank_line_that_says_it_is_something_else_is_no_side(
    api: TestClient, store_path: Path, named_first: bool, text: str, amount: str
) -> None:
    """A withdrawal is tried without its built-in rule: with it, it is a transfer with
    Efectivo already."""
    with sqlite3.connect(store_path) as connection:
        connection.execute("DELETE FROM rule WHERE built_in_code = 'atm'")
    uploads: list[Callable[[], Json]] = [
        lambda: caixabank(
            api,
            (5, 138.0 if amount.startswith("-") else -138.0),
            text=("Traspaso", OWNER),
        ),
        lambda: uploaded(
            api,
            "openbank.xls",
            openbank_account_file(("05/11/2026", "05/11/2026", text, amount, "900,00")),
        ),
    ]
    if not named_first:
        uploads.reverse()

    made = [m for send in uploads for m in send()["movements_created"]]

    named, other = made if named_first else made[::-1]
    assert_with_inversiones(api, named)
    assert movement(api, other)["transfer"] is None


@pytest.mark.parametrize("openbank_first", [True, False])
def test_undoing_the_second_upload_puts_everything_back(
    api: TestClient, openbank_first: bool
) -> None:
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, (5, "138,00")),
        lambda: caixabank(api, (5, -138.0)),
    ]
    if not openbank_first:
        uploads.reverse()
    uploads[0]()
    before = everything(api)
    change = uploads[1]()["change_id"]
    assert everything(api) != before

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert everything(api) == before


def test_a_payment_proposed_as_a_refund_of_the_line_is_searched_again(
    api: TestClient, capture: Capture
) -> None:
    (expense,) = caixabank(api, (4, -138.0))["movements_created"]
    payment = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena"
    ).json()["movement_id"]
    assert movement(api, payment)["splits"][0]["refund_of"] == expense
    before = everything(api)

    file = openbank(api, (5, "138,00"))

    assert_one_transfer(api, file["movements_created"][0], expense)
    (split,) = movement(api, payment)["splits"]
    assert (split["kind"], split["category"]) == ("income", "Otros ingresos")
    assert movement(api, payment)["status"] == "pending"

    assert api.post(f"/api/changes/{file['change_id']}/undo").status_code == 200
    assert everything(api) == before


def test_a_payment_the_ai_would_refund_with_the_line_is_searched_again(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    """The AI's answer, logged beside the code's, names the line too."""
    (expense,) = caixabank(api, (3, -138.0))["movements_created"]
    capture(
        "Openbank info: pago con tu tarjeta **0000 el 04/11 18:18 por 60,00 EUR "
        "en RESTAURANTE EJEMPLO ES."
    )
    ai.refund = [(expense, 2500)]
    payment = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López G. por restaurante"
    ).json()["movement_id"]
    assert movement(api, payment)["proposal"]["alternative"]
    ai.refund = None

    openbank(api, (5, "138,00"))

    assert not movement(api, payment)["proposal"]["alternative"]


def test_a_payment_the_owner_made_a_transfer_is_not_searched_again(
    api: TestClient, capture: Capture
) -> None:
    """It was proposed as a refund of the line, but it no longer is one."""
    caixabank(api, (4, -138.0))
    payment = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena"
    ).json()["movement_id"]
    turn_into_cash(api, payment)
    before = movement(api, payment)

    openbank(api, (5, "138,00"))

    after = movement(api, payment)
    assert (after["transfer"], after["splits"]) == (before["transfer"], [])


def test_a_payment_is_never_proposed_as_a_refund_of_a_transfers_side(
    api: TestClient, capture: Capture
) -> None:
    openbank(api, (4, "138,00"))
    caixabank(api, (4, -138.0))

    payment = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena"
    ).json()["movement_id"]

    (split,) = movement(api, payment)["splits"]
    assert split["kind"] == "income"


def confirm(api: TestClient, movement_id: int) -> None:
    assert api.post(f"/api/movements/{movement_id}/confirm").is_success


def choose_ocio(api: TestClient, movement_id: int) -> None:
    assert api.put(
        f"/api/movements/{movement_id}/splits", json={"category": "Ocio"}
    ).is_success


def turn_into_cash(api: TestClient, movement_id: int) -> None:
    assert api.put(
        f"/api/movements/{movement_id}/transfer", json={"account": "Efectivo"}
    ).is_success


@pytest.mark.parametrize("by_hand", [confirm, turn_into_cash])
def test_a_transfer_the_owner_confirmed_or_changed_is_left_alone(
    api: TestClient, by_hand: Callable[[TestClient, int], None]
) -> None:
    (named,) = openbank(api, (5, "138,00"))["movements_created"]
    by_hand(api, named)
    before = movement(api, named)

    (other,) = caixabank(api, (5, -138.0))["movements_created"]

    assert movement(api, named) == before
    assert movement(api, other)["transfer"] is None


@pytest.mark.parametrize("by_hand", [confirm, choose_ocio, turn_into_cash])
def test_an_expense_the_owner_confirmed_or_changed_is_left_alone(
    api: TestClient, by_hand: Callable[[TestClient, int], None]
) -> None:
    (other,) = caixabank(api, (5, -138.0))["movements_created"]
    by_hand(api, other)
    before = movement(api, other)

    (named,) = openbank(api, (5, "138,00"))["movements_created"]

    assert movement(api, other) == before
    assert_with_inversiones(api, named)


def test_an_expense_the_owner_entered_by_hand_is_left_alone(api: TestClient) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "CaixaBank", "amount_cents": -13800, "date": "2026-11-05"},
    ).json()["id"]
    assert caixabank(api, (5, -138.0))["lines_joined"] == 1

    (named,) = openbank(api, (5, "138,00"))["movements_created"]

    assert movement(api, entered)["transfer"] is None
    assert_with_inversiones(api, named)


def by_day(api: TestClient, file: Json) -> dict[int, int]:
    """The movements an upload created, by their day of November."""
    return {
        int(movement(api, made)["date"][-2:]): made
        for made in file["movements_created"]
    }


@pytest.mark.parametrize("openbank_first", [True, False])
@pytest.mark.parametrize("two_named", [True, False])
@pytest.mark.parametrize(("near", "far"), [(2, 6), (4, 1)])
def test_of_two_lines_of_the_amount_the_nearest_is_the_other_side(
    api: TestClient, openbank_first: bool, two_named: bool, near: int, far: int
) -> None:
    """Whichever bank has the two, and wherever the nearest is in its file."""
    days = sorted((near, far), reverse=True)
    uploads: list[tuple[str, Callable[[], Json]]] = [
        (
            "openbank",
            lambda: openbank(
                api, *((d, "138,00") for d in (days if two_named else [3]))
            ),
        ),
        (
            "caixabank",
            lambda: caixabank(
                api, *((d, -138.0) for d in ([3] if two_named else days))
            ),
        ),
    ]
    if not openbank_first:
        uploads.reverse()

    made = {bank: by_day(api, send()) for bank, send in uploads}

    two, one = made["openbank"], made["caixabank"]
    if not two_named:
        two, one = one, two
    assert_one_transfer(api, one[3], two[near])
    left = movement(api, two[far])
    assert left["status"] == "pending"
    if two_named:
        assert_with_inversiones(api, two[far])
    else:
        assert left["transfer"] is None


@pytest.mark.parametrize("openbank_first", [True, False])
@pytest.mark.parametrize("two_named", [True, False])
def test_of_two_lines_at_the_same_distance_none_is_paired_and_the_inbox_asks(
    api: TestClient, openbank_first: bool, two_named: bool
) -> None:
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, *((d, "138,00") for d in ([5, 3] if two_named else [4]))),
        lambda: caixabank(api, *((d, -138.0) for d in ([4] if two_named else [5, 3]))),
    ]
    if not openbank_first:
        uploads.reverse()

    made = [m for send in uploads for m in send()["movements_created"]]

    assert [movement(api, m)["status"] for m in made] == ["pending"] * 3
    assert api.get("/api/inbox").json()["count"] == 3
    with_inversiones = [m for m in made if movement(api, m)["transfer"]]
    assert len(with_inversiones) == (2 if two_named else 1)
    for named in with_inversiones:
        assert_with_inversiones(api, named)


@pytest.mark.parametrize("openbank_first", [True, False])
def test_a_tie_is_asked_even_when_a_rule_would_confirm_the_line(
    api: TestClient, openbank_first: bool
) -> None:
    rule = {"kind": "income", "match_text": "Carla Openbank", "category": "Nómina"}
    assert api.post("/api/rules", json=rule).is_success
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, (5, "-138,00"), (3, "-138,00")),
        lambda: caixabank(api, (4, 138.0)),
    ]
    if not openbank_first:
        uploads.reverse()
    first = uploads[0]()["movements_created"]
    before = everything(api)

    second = uploads[1]()

    made = first + second["movements_created"]
    assert [movement(api, m)["status"] for m in made] == ["pending"] * 3
    assert api.post(f"/api/changes/{second['change_id']}/undo").status_code == 200
    assert everything(api) == before


@pytest.mark.parametrize("openbank_first", [True, False])
def test_a_line_a_rule_would_confirm_is_the_other_side_all_the_same(
    api: TestClient, openbank_first: bool
) -> None:
    rule = {"kind": "income", "match_text": "Carla Openbank", "category": "Nómina"}
    assert api.post("/api/rules", json=rule).is_success
    uploads: list[Callable[[], Json]] = [
        lambda: openbank(api, (5, "-138,00")),
        lambda: caixabank(api, (5, 138.0)),
    ]
    if not openbank_first:
        uploads.reverse()

    (side,), (other,) = [send()["movements_created"] for send in uploads]

    assert_one_transfer(api, side, other)


def test_a_line_separated_from_a_wrong_join_is_paired_too(api: TestClient) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "CaixaBank", "amount_cents": -13800, "date": "2026-11-05"},
    ).json()["id"]
    caixabank(api, (5, -138.0))
    (named,) = openbank(api, (5, "138,00"))["movements_created"]
    before = everything(api)

    separated = api.post(f"/api/movements/{entered}/unjoin").json()

    assert_one_transfer(api, named, separated["movement_created"])
    assert api.post(f"/api/changes/{separated['change_id']}/undo").status_code == 200
    assert everything(api) == before
