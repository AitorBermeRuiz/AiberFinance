"""The containers as a server runs them, on a made-up store: `make containers-check`.

It needs Docker. The app starts as a project of its own, so it meets neither the real one
nor `make containers-demo`, and is taken away at the end.
"""

import http.client
import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pyrage import x25519  # type: ignore[import-untyped]

REPO = Path(__file__).parents[1]
PORT = 8082
COMMIT = "0123456789abcdef0123456789abcdef01234567"
# As .env holds it, and nothing the images may keep.
TOKEN = "dev-token"
COMPOSE = [
    "docker",
    "compose",
    "--env-file",
    "/dev/null",
    "-p",
    "aiberfinance-check",
    "-f",
    "deploy/compose.yaml",
    "-f",
    "deploy/compose.demo.yaml",
]
NOTICE = {
    "source": "openbank",
    "raw_text": "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR "
    "en FERRETERIA CONTENEDOR ES.",
}


def run(*command: str, cwd: Path = REPO, stdin: str | None = None) -> str:
    done = subprocess.run(
        command,
        cwd=cwd,
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        env=os.environ
        | {"AIBERFINANCE_COMMIT": COMMIT, "AIBERFINANCE_DEMO_WEB_PORT": str(PORT)},
    )
    assert done.returncode == 0, f"{' '.join(command)}\n{done.stdout}{done.stderr}"
    return done.stdout


def compose(*command: str) -> str:
    return run(*COMPOSE, *command)


def container(name: str) -> Any:
    return json.loads(run("docker", "inspect", compose("ps", "-q", name).strip()))[0]


def ask(
    path: str, body: object = None, headers: dict[str, str] | None = None
) -> tuple[int, http.client.HTTPMessage, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    try:
        connection.request(
            "GET" if body is None else "POST",
            path,
            None if body is None else json.dumps(body),
            {"Content-Type": "application/json"} | (headers or {}),
        )
        answer = connection.getresponse()
        return answer.status, answer.headers, answer.read()
    finally:
        connection.close()


def inbox_count() -> int:
    status, _, body = ask("/api/inbox")
    assert status == 200, body
    return int(json.loads(body)["count"])


@pytest.fixture(scope="module", autouse=True)
def app() -> Iterator[None]:
    try:
        compose("up", "--build", "--detach", "--wait")
        yield
    finally:
        compose("down", "--volumes", "--rmi", "local")


def test_one_address_serves_the_web_app_and_the_api() -> None:
    status, headers, page = ask("/")
    assert status == 200
    assert b"<title>AiberFinance</title>" in page
    # Asked for again on every load: a deploy shows on the next one.
    assert headers["Cache-Control"] == "no-cache"

    script = page.decode().split('src="')[1].split('"')[0]
    status, headers, _ = ask(script)
    assert status == 200
    assert "immutable" in headers["Cache-Control"]

    assert ask("/api/summary")[0] == 200


def test_the_service_worker_and_the_manifest_are_never_reused() -> None:
    for path, kind in [
        ("/sw.js", "application/javascript"),
        ("/manifest.webmanifest", "application/manifest+json"),
    ]:
        status, headers, _ = ask(path)
        assert status == 200
        assert headers["Content-Type"] == kind
        assert headers["Cache-Control"] == "no-cache"


def test_a_script_of_an_older_build_is_missing_and_not_the_page() -> None:
    assert ask("/assets/index-older.js")[0] == 404


def test_the_service_answers_the_commit_its_image_was_built_from() -> None:
    assert json.loads(ask("/api/deploy")[2]) == {"commit": COMMIT}


def test_only_the_web_answers_and_only_on_the_loopback() -> None:
    assert not any(container("service")["NetworkSettings"]["Ports"].values())
    assert container("web")["NetworkSettings"]["Ports"] == {
        "8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(PORT)}]
    }


@pytest.mark.parametrize("headers", [{}, {"X-Api-Token": "wrong-token"}])
def test_the_capture_door_refuses_a_notice_without_the_token(
    headers: dict[str, str],
) -> None:
    before = inbox_count()

    assert ask("/api/capture/notices", NOTICE, headers)[0] == 401

    assert inbox_count() == before


def test_an_upload_larger_than_nginx_takes_by_default_reaches_the_service() -> None:
    # The service's own refusal: too much for one file, said in its one shape.
    files = [{"name": "extracto.csv", "content": "QUJD" * 2_000_000}]

    status, _, body = ask("/api/statements", {"files": files})

    assert status == 422
    assert "Petición no válida" in json.loads(body)["detail"]


def test_the_store_outlives_a_restart_and_a_rebuild_of_the_containers() -> None:
    before = inbox_count()
    assert ask("/api/capture/notices", NOTICE, {"X-Api-Token": TOKEN})[0] == 200
    assert inbox_count() == before + 1

    compose("restart")
    compose("up", "--detach", "--wait")
    assert inbox_count() == before + 1

    compose("down")
    compose("up", "--build", "--detach", "--wait")
    assert inbox_count() == before + 1


def test_a_backup_taken_in_the_container_lands_in_its_folder() -> None:
    key = x25519.Identity.generate().to_public()
    path = compose(
        "exec", "-T", "-e", f"AIBERFINANCE_BACKUP_PUBLIC_KEY={key}",
        "service", "python", "-m", "aiberfinance.backups",
    ).strip()  # fmt: skip

    assert path.startswith("/backups/aiberfinance-")
    head = compose("exec", "-T", "service", "head", "-c", "21", path)
    assert head == "age-encryption.org/v1"


def test_the_web_finds_a_service_container_that_was_replaced() -> None:
    compose("up", "--detach", "--wait", "--force-recreate", "--no-deps", "service")

    assert ask("/api/inbox")[0] == 200


def test_the_images_hold_no_secret_and_no_store() -> None:
    for name in ("service", "web"):
        image = container(name)["Image"]
        kept = run("docker", "image", "inspect", image) + run(
            "docker", "history", "--no-trunc", "--format", "{{.CreatedBy}}", image
        )
        assert "TOKEN" not in kept
        assert "API_KEY" not in kept
        # A new container of the image, without the volume: only what the image holds.
        found = run(
            "docker", "run", "--rm", "--user", "0", "--entrypoint", "find", image,
            "/", "-xdev", "(", "-name", ".env*", "-o", "-name", "*.db", "-o",
            "-name", ".scratch", "-o", "-name", "design", ")", "-print",
        )  # fmt: skip
        assert found == ""


def test_the_build_context_leaves_every_private_file_out(tmp_path: Path) -> None:
    checkout, sent = tmp_path / "checkout", tmp_path / "sent"
    needed = {
        "deploy/nginx.conf",
        "service/pyproject.toml",
        "service/src/aiberfinance/api.py",
        "web/build/offline-worker.ts",
        "web/package.json",
        "web/src/main.tsx",
    }
    private = {
        ".env",
        ".env.production",
        ".scratch/notes.md",
        "design/board.html",
        "aiberfinance.db",
        "service/.env",
        "service/aiberfinance.db",
        "service/src/.env",
        "service/src/aiberfinance/aiberfinance.db",
        "service/src/aiberfinance/aiberfinance.db-journal",
        "web/.env.local",
        "web/src/.env",
        "web/src/design/board.html",
        "web/public/store.sqlite3",
        ".git/config",
    }
    for path in needed | private:
        file = checkout / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("made up", encoding="utf-8")
    rules = (REPO / ".dockerignore").read_text("utf-8")
    (checkout / ".dockerignore").write_text(rules, encoding="utf-8")

    # An image that is the whole context, written to a folder.
    run(
        "docker", "build", "-f-", "--output", f"type=local,dest={sent}", str(checkout),
        stdin="FROM scratch\nCOPY . /\n",
    )  # fmt: skip

    files = (path for path in sent.rglob("*") if path.is_file())
    assert {path.relative_to(sent).as_posix() for path in files} == needed
