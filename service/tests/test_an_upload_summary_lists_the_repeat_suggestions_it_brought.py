"""«Subir extracto» says which «¿Se repite cada mes?» cards the upload brought."""

from typing import Any

from conftest import card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient

GYM = "GIMNASIO EJEMPLO"


def uploaded(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (file,) = upload(
        api,
        ("extracto.xls", openbank_account_file(*lines, downloaded="06/11/2026 9:30h")),
        load_before_start=True,
    ).json()["files"]
    assert file["outcome"] == "imported", file
    return dict(file)


def test_the_summary_lists_the_suggestion_the_lines_complete(api: TestClient) -> None:
    file = uploaded(
        api,
        card_purchase_line("05/10/2026", GYM, "-8,49", "983,02"),
        card_purchase_line("05/09/2026", GYM, "-8,49", "991,51"),
    )

    (suggestion,) = file["repeat_suggestions"]
    assert suggestion | {"movement_id": 0} == {
        "merchant": GYM,
        "amount_cents": 849,
        "movement_id": 0,
    }
    assert len(api.get("/api/inbox").json()["repeat_suggestions"]) == 1


def test_a_suggestion_an_earlier_upload_brought_is_not_listed_again(
    api: TestClient,
) -> None:
    uploaded(
        api,
        card_purchase_line("05/10/2026", GYM, "-8,49", "983,02"),
        card_purchase_line("05/09/2026", GYM, "-8,49", "991,51"),
    )

    second = uploaded(
        api,
        card_purchase_line("03/11/2026", "PANADERIA EJEMPLO", "-2,50", "980,52"),
        card_purchase_line("05/10/2026", GYM, "-8,49", "983,02"),
    )

    assert second["repeat_suggestions"] == []
