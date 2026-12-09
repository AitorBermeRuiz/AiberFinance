"""The private check, run the way `make private-check` runs it, on made-up samples."""

import os
import subprocess
import sys
from pathlib import Path

CHECK = Path(__file__).with_name("private_check.py")
NOTICES = (
    "Openbank\n"
    "03/11/26, 13:46: Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por "
    "31,07 EUR en FERRETERIA INVENTADA 4000 1234 5678 9010 ES.\n"
    "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por "
    "31,07 EUR en FERRETERIA INVENTADA 4000 1234 5678 9010 ES.\n"  # the same notice
    "Has recibido un Bizum de 18,22  EUR de Lucía Ejemplo P. por Cena\n"
    "Un cobro nuevo de 9,15 EUR que el lector no conoce\n"
)


def run_check(folder: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK)],
        cwd=folder,
        # Without git's hook variables, which would point it at the real repo.
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        capture_output=True,
        encoding="utf-8",
        check=True,
    )


def test_it_counts_what_the_reader_and_the_trimming_do_and_prints_no_sample(
    tmp_path: Path,
) -> None:
    samples = tmp_path / ".scratch"
    samples.mkdir()
    (samples / "notices.txt").write_text(NOTICES, encoding="utf-8")

    output = run_check(tmp_path).stdout

    assert output.splitlines() == [
        "Notices: 4 different",
        "  read as a card purchase: 1",
        "  read as a received Bizum: 1",
        "  read as nothing: 2, 1 of them holding an amount",
        "Texts: 5",
        "  keep a run of 10 or more digits after trim: 0",
        "  change when trimmed twice: 0",
    ]


def test_without_a_sample_folder_it_says_so(tmp_path: Path) -> None:
    assert "No .scratch/ here" in run_check(tmp_path).stdout
