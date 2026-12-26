"""An upload may take minutes: the service says, while it goes on, which step each file is
at and what the steps before it found, and the answer keeps them."""

from dataclasses import replace
from typing import Any

from conftest import FakeAI, card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_uploading_a_statement_of_an_unknown_format import (
    FILE_NAME,
    NEW_ACCOUNT,
    NOVEMBER,
    PROPOSAL,
    accept,
)

from aiberfinance.ai.port import (
    ExpenseQuestion,
    TemplateProposal,
    TemplateQuestion,
)

TWO_PURCHASES = openbank_account_file(
    card_purchase_line("02/11/2026", "FERRETERIA EJEMPLO", "-8,41", "991,59"),
    card_purchase_line("01/11/2026", "LIBRERIA EJEMPLO", "-12,30", "1.000,00"),
)
NOT_ASKED = {"total": 0, "asked": 0, "failed": 0}


def under_way(api: TestClient) -> list[dict[str, Any]]:
    files = api.get("/api/statements/under-way").json()["files"]
    assert isinstance(files, list)
    return files


def test_each_question_to_the_ai_is_counted_as_it_is_answered(
    api: TestClient, ai: FakeAI
) -> None:
    seen: list[list[dict[str, Any]]] = []

    def classify(question: ExpenseQuestion) -> str:
        seen.append(under_way(api))
        return "Hogar"

    ai.classify_expense = classify  # type: ignore[method-assign]

    answer = upload(api, ("cuenta.xls", TWO_PURCHASES), ("otro.txt", b"nada")).json()

    first, second = seen
    assert first[0]["step"] == "classifying"
    assert first[0]["template"] == "Openbank, cuenta"
    assert first[0]["asked_columns"] is False
    assert (first[0]["lines_read"], first[0]["lines_new"]) == (2, 2)
    assert first[0]["expenses"] == {"total": 2, "asked": 0, "failed": 0}
    assert second[0]["expenses"] == {"total": 2, "asked": 1, "failed": 0}
    assert (first[1]["file_name"], first[1]["step"]) == ("otro.txt", "waiting")
    imported, refused = (file["steps"] for file in answer["files"])
    assert (imported["step"], imported["outcome"]) == ("saving", "imported")
    assert imported["expenses"] == {"total": 2, "asked": 2, "failed": 0}
    assert (imported["lines_joined"], imported["movements_created"]) == (0, 2)
    assert (refused["step"], refused["outcome"]) == ("template", "refused")
    assert refused["detail"] == answer["files"][1]["detail"]
    assert refused["asked_columns"] is False  # it is no table: nothing to ask


def test_nothing_is_under_way_before_an_upload_or_after_it(api: TestClient) -> None:
    assert under_way(api) == []
    upload(api, ("cuenta.xls", TWO_PURCHASES))
    assert under_way(api) == []


def test_a_question_the_ai_does_not_answer_is_counted_as_failed(
    api: TestClient, ai: FakeAI
) -> None:
    ai.fails = True

    (file,) = upload(api, ("cuenta.xls", TWO_PURCHASES)).json()["files"]

    assert file["steps"]["outcome"] == "imported"
    assert file["steps"]["expenses"] == {"total": 2, "asked": 2, "failed": 2}


def test_a_statement_uploaded_again_has_nothing_new_and_asks_nothing(
    api: TestClient,
) -> None:
    upload(api, ("cuenta.xls", TWO_PURCHASES))

    (file,) = upload(api, ("cuenta.xls", TWO_PURCHASES)).json()["files"]

    assert file["steps"]["lines_new"] == 0
    assert file["steps"]["expenses"] == NOT_ASKED


def test_an_unknown_format_says_that_the_ai_is_asked_and_goes_on_once_approved(
    api: TestClient, ai: FakeAI
) -> None:
    seen: list[dict[str, Any]] = []

    def describe(question: TemplateQuestion) -> TemplateProposal:
        seen.extend(under_way(api))
        return PROPOSAL

    ai.propose_statement_template = describe  # type: ignore[method-assign]

    (preview,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    assert (seen[0]["step"], seen[0]["asked_columns"]) == ("template", True)
    assert seen[0]["columns"] is None
    steps = preview["steps"]
    assert (steps["step"], steps["outcome"]) == ("reading", "needs_review")
    assert steps["columns"] == PROPOSAL.columns
    assert (steps["template"], steps["lines_read"]) == (None, 3)

    (file,) = accept(api, preview["preview_id"], {"new_account": NEW_ACCOUNT}).json()[
        "files"
    ]

    steps = file["steps"]
    assert (steps["step"], steps["outcome"]) == ("saving", "imported")
    assert steps["template"] == "Banco Ejemplo, cuenta"
    assert (steps["asked_columns"], steps["columns"]) == (True, PROPOSAL.columns)


def test_a_format_the_ai_cannot_describe_is_refused_at_its_template(
    api: TestClient, ai: FakeAI
) -> None:
    ai.fails = True

    (file,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    steps = file["steps"]
    assert (steps["step"], steps["outcome"]) == ("template", "refused")
    assert (steps["asked_columns"], steps["columns"]) == (True, None)


def test_columns_the_file_does_not_have_are_not_told_as_found(
    api: TestClient, ai: FakeAI
) -> None:
    ai.template = replace(PROPOSAL, columns=PROPOSAL.columns | {"amount": "Total"})

    (file,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    steps = file["steps"]
    assert (steps["step"], steps["outcome"]) == ("template", "refused")
    assert steps["columns"] is None


def test_a_line_that_cannot_be_read_is_refused_at_the_reading(api: TestClient) -> None:
    broken = openbank_account_file(
        ("04/11/2026", "04/11/2026", "COMPRA EJEMPLO", "nada", "991,59")
    )

    (file,) = upload(api, ("cuenta.xls", broken)).json()["files"]

    steps = file["steps"]
    assert (steps["step"], steps["outcome"]) == ("reading", "refused")
    assert (steps["template"], steps["lines_read"]) == ("Openbank, cuenta", None)
