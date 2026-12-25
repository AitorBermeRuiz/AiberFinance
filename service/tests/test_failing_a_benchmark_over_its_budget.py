"""The benchmark's verdict: it fails when any measurement is over its budget, and says in
one table which one. The timings themselves are `make bench`'s."""

import gzip
import random
from pathlib import Path

import pytest
from benchmark import Measurement, initial_javascript, request, run
from conftest import demo_app
from fastapi.testclient import TestClient

WITHIN = Measurement("Reading a screen", 300, "ms", lambda _: 300.0)
OVER = Measurement("Capturing a notice", 200, "ms", lambda _: 200.4)


def test_one_result_over_its_budget_fails_and_is_marked_in_the_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert run([OVER, WITHIN], tmp_path) == 1

    table = (
        "| Measurement | Budget | Result |\n"
        "| --- | ---: | ---: |\n"
        "| Capturing a notice | 200 ms | **200.4 ms, over budget** |\n"
        "| Reading a screen | 300 ms | 300.0 ms |\n"
    )
    assert capsys.readouterr().out == table
    assert summary.read_text(encoding="utf-8") == table


def test_every_result_within_its_budget_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    assert run([WITHIN], tmp_path) == 0


def test_the_initial_javascript_is_what_the_page_names(tmp_path: Path) -> None:
    assets = tmp_path / "assets"
    assets.mkdir()
    for position, name in enumerate(("index.js", "shared.js", "a-screen.js")):
        (assets / name).write_bytes(random.Random(position).randbytes(5000))
    (tmp_path / "index.html").write_text(
        '<script type="module" crossorigin src="/assets/index.js"></script>'
        '<link rel="modulepreload" crossorigin href="/assets/shared.js">',
        encoding="utf-8",
    )

    named = sum(
        len(gzip.compress((assets / name).read_bytes(), 6))
        for name in ("index.js", "shared.js")
    )
    assert initial_javascript(tmp_path) == named / 1000


def test_a_page_that_names_no_script_is_not_taken_as_zero(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")

    with pytest.raises(ValueError, match="names no script"):
        initial_javascript(tmp_path)


def test_a_refused_request_is_not_taken_as_a_fast_one(store_path: Path) -> None:
    with TestClient(demo_app(store_path)):
        pass  # opening it creates the store
    ignored = request(
        "POST",
        "/api/capture/notices",
        {"source": "openbank", "raw_text": "Un aviso que no es de un movimiento."},
        done=lambda capture: capture["status"] == "created",
    )

    with pytest.raises(RuntimeError, match="did not do what is being timed"):
        ignored(store_path)
