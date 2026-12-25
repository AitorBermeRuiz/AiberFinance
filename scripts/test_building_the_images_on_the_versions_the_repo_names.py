"""The images' base versions are written in the Dockerfiles, which cannot read them from the
files that name them for everything else."""

import re
from pathlib import Path

REPO = Path(__file__).parents[1]


def base_versions(dockerfile: str, image: str) -> set[str]:
    text = (REPO / "deploy" / dockerfile).read_text("utf-8")
    return set(re.findall(rf"^FROM {image}:([\d.]+)-", text, re.MULTILINE))


def test_the_service_runs_on_the_python_it_is_checked_on() -> None:
    python = (REPO / "service/.python-version").read_text("utf-8").strip()

    assert base_versions("service.Dockerfile", "python") == {python}


def test_the_web_is_built_with_the_node_it_is_checked_on() -> None:
    node = (REPO / "web/.nvmrc").read_text("utf-8").strip()

    assert base_versions("web.Dockerfile", "node") == {node}
