"""Measures what the owner waits for and fails when anything is over its budget.

It runs the service on the demo store, generated on a fixed day so every run measures the
same data, with the made-up AI: nothing leaves the machine. The web must be built already;
`make bench` does both. In CI the table also goes to the run's summary.

    uv run python demo/benchmark.py
"""

import gzip
import logging
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from generate import MERCHANTS, generate, statement
from serve import DemoAI

from aiberfinance.api import create_app
from aiberfinance.shared.clock import MADRID

# The budgets, from the spec. They are raised only with the owner's approval.
SCREEN_READ_MS = 300
CAPTURE_MS = 200
STATEMENT_UPLOAD_MS = 3000
INITIAL_JAVASCRIPT_KB = 300  # gzipped

# How many times each request is timed: its result is the median.
SAMPLES = 10
# The end-to-end suite's moment.
NOW = datetime(2026, 12, 16, 13, 0, tzinfo=MADRID)
CAPTURE_TOKEN = "benchmark-capture-token"
WEB_BUILD = Path(__file__).parents[2] / "web" / "dist"


@dataclass(frozen=True)
class Measurement:
    name: str
    budget: float
    unit: str
    measure: Callable[[Path], float]  # takes the demo store's path


def request(
    method: str,
    path: str,
    body: Any = None,
    *,
    done: Callable[[Any], bool] = lambda _: True,
) -> Callable[[Path], float]:
    """Times the request in milliseconds, each time on a fresh copy of the demo store, so no
    sample finds what an earlier one wrote. done says whether the answer did the work: a file
    refused or a notice ignored also answers 200, and fast."""

    def sample(demo: Path) -> float:
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder) / "store.db"
            shutil.copy(demo, store)
            app = create_app(
                store, capture_token=CAPTURE_TOKEN, now=lambda: NOW, ai=DemoAI()
            )
            with TestClient(app, headers={"X-Api-Token": CAPTURE_TOKEN}) as api:
                # The first request also builds the app, which the owner never waits for.
                api.get("/api/deploy").raise_for_status()
                start = time.perf_counter()
                answer = api.request(method, path, json=body)
                elapsed = time.perf_counter() - start
            answer.raise_for_status()
            if not done(answer.json()):
                raise RuntimeError(f"{method} {path} did not do what is being timed")
            return elapsed * 1000

    return lambda demo: statistics.median(sample(demo) for _ in range(SAMPLES))


def three_hundred_lines() -> Any:
    """A statement of 300 purchases of this month with amounts the store does not hold, so
    nearly every line becomes a movement with its proposal: the slowest a line can be."""
    first_day = NOW.date().replace(day=1)
    purchases = [
        (
            first_day + timedelta(days=line // 20),
            MERCHANTS[line % len(MERCHANTS)][1],
            20_000 + line,
        )
        for line in range(300)
    ]
    return statement(purchases, downloaded=NOW.date()).model_dump(mode="json")


def initial_javascript(build: Path) -> float:
    """What the page loads before it shows anything, gzipped, in kB: the scripts that
    index.html names, and not those a screen asks for later."""
    page = (build / "index.html").read_text(encoding="utf-8")
    scripts = set(re.findall(r'(?:src|href)="/([^"]+\.js)"', page))
    if not scripts:
        raise ValueError(f"{build / 'index.html'} names no script")
    return sum(len(gzip.compress((build / s).read_bytes(), 6)) for s in scripts) / 1000


def screen_read(name: str, path: str) -> Measurement:
    return Measurement(name, SCREEN_READ_MS, "ms", request("GET", path))


# To measure something else, add its entry here.
MEASUREMENTS = (
    screen_read("Reading the summary", "/api/summary"),
    screen_read("Reading the inbox", "/api/inbox"),
    screen_read("Reading the budget", "/api/budget"),
    screen_read("Reading the budget's year", "/api/budget/year"),
    screen_read("Reading the flat's month", "/api/assets/1/month"),
    screen_read("Reading the flat's year", "/api/assets/1/year"),
    screen_read("Reading net worth", "/api/net-worth"),
    screen_read("Reading the recurring payments", "/api/recurring"),
    screen_read("Reading the reconciliation", "/api/reconciliation"),
    screen_read("Reading the reminders", "/api/reminders"),
    screen_read("Listing every movement", "/api/movements"),
    Measurement(
        "Capturing a notice",
        CAPTURE_MS,
        "ms",
        request(
            "POST",
            "/api/capture/notices",
            {
                "source": "openbank",
                "raw_text": "Openbank info: pago con tu tarjeta **0000 el 16/12 12:45 "
                "por 12,40 EUR en RESTAURANTE EJEMPLO ES.",
            },
            done=lambda capture: capture["status"] == "created",
        ),
    ),
    Measurement(
        "Uploading a statement of 300 lines",
        STATEMENT_UPLOAD_MS,
        "ms",
        request(
            "POST",
            "/api/statements",
            three_hundred_lines(),
            done=lambda upload: (
                upload["files"][0].get("lines_read") == 300
                and upload["files"][0]["outcome"] == "imported"
            ),
        ),
    ),
    Measurement(
        "Initial web JavaScript, gzipped",
        INITIAL_JAVASCRIPT_KB,
        "kB",
        lambda _: initial_javascript(WEB_BUILD),
    ),
)


def run(measurements: Sequence[Measurement], demo: Path) -> int:
    """Prints the table, and answers the exit code: 1 when anything is over its budget."""
    rows = ["| Measurement | Budget | Result |", "| --- | ---: | ---: |"]
    failed = False
    for m in measurements:
        result = m.measure(demo)
        over = result > m.budget
        failed = failed or over
        shown = f"{result:.1f} {m.unit}"
        rows.append(
            f"| {m.name} | {m.budget:g} {m.unit} "
            f"| {f'**{shown}, over budget**' if over else shown} |"
        )
    table = "\n".join(rows)
    print(table)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            print(table, file=file)
    return 1 if failed else 0


def main() -> int:
    # Each sample starts the service, which would say every time that its backups are off.
    logging.getLogger("aiberfinance").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as folder:
        demo = Path(folder) / "demo.db"
        generate(demo, seed=1, today=NOW.date())
        return run(MEASUREMENTS, demo)


if __name__ == "__main__":
    sys.exit(main())
