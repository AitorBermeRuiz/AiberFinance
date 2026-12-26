"""The web container's nginx must not cut an upload the web still waits for: each has its own
limit, in a file that cannot read the other's."""

import re
from pathlib import Path

REPO = Path(__file__).parents[1]


def found(pattern: str, file: str) -> int:
    match = re.search(pattern, (REPO / file).read_text("utf-8"), re.MULTILINE)
    assert match, f"{file} no longer says how long it waits as this test reads it"
    return int(match[1])


def test_nginx_waits_for_an_answer_longer_than_the_web() -> None:
    nginx_minutes = found(r"^\s*proxy_read_timeout (\d+)m;", "deploy/nginx.conf")
    web_minutes = found(
        r"^const UPLOAD_PATIENCE_MS = (\d+) \* 60_000;", "web/src/api/service.ts"
    )

    assert nginx_minutes > web_minutes
