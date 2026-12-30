"""The statements reach as far as the credit card's file does, when the accounts' go further."""

from conftest import Clock, FakePush, upload
from fastapi.testclient import TestClient
from test_reminding_of_the_months_surplus import at, reminded_of
from test_the_upload_summary_says_the_firm_surplus import files


def test_an_older_card_file_holds_the_statements_back(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    at(clock, 2026, 11, 30, 10)
    account, _, second_account = files("30/11/2026")
    _, card, _ = files("05/11/2026")
    answered = upload(service, account, card, second_account).json()["files"]
    assert [a["outcome"] for a in answered] == ["imported"] * 3, answered

    summary = service.get("/api/summary", params={"month": "2026-11"}).json()
    assert summary["statements_until"] == "2026-11-05"

    at(clock, 2026, 11, 30, 18)
    assert [r.statements_missing for _, r in reminded_of(push, 2)] == [True, True]
