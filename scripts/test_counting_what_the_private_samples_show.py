"""The private check, run the way `make private-check` runs it, on made-up samples."""

import os
import subprocess
import sys
from datetime import date
from email.message import EmailMessage
from pathlib import Path

sys.path.append(str(Path(__file__).parents[1] / "service" / "tests"))
from caixabank_files import caixabank_account_file  # type: ignore[import-not-found]  # noqa: E402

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
# A CaixaBank alert email's HTML body, in the shape of the real ones.
CAIXABANK_EMAIL = """<html><head><title>CaixaBank</title></head><body><table>
<tr><td>CaixaBank te informa</td></tr>
<tr><td><b> Aviso de transferencia</b></td></tr>
<tr><td>&nbsp;
<br>El 05-11-26 se ha realizado un {kind} de ahorro casa en la cuenta acabada en 987 por
un importe de 260,00 EUR realizada por ANA LOPEZ GARCIA.
<br/><br/>
Recuerda que puedes gestionar la informaci&oacute;n de tus cuentas.
</td></tr></table></body></html>
"""


def write_email(path: Path, html: str) -> None:
    message = EmailMessage()
    message["Subject"] = "Aviso de transferencia"
    message.set_content(html, subtype="html")
    path.write_bytes(message.as_bytes())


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
    write_email(samples / "made.eml", CAIXABANK_EMAIL.format(kind="CARGO"))
    write_email(samples / "received.eml", CAIXABANK_EMAIL.format(kind="ABONO"))
    (samples / "caixa.xls").write_bytes(
        caixabank_account_file(
            (date(2026, 11, 3), "RECIBO UNICO EJEMPLO", "CUOTA 01-11-2026", -9.5, 90.5),
            (date(2026, 11, 2), "DISNEY PLUS", "", -5.0, 100.0),
            (date(2026, 11, 1), "ahorro", "Ana", -20.0, 105.0),
        )
    )

    output = run_check(tmp_path).stdout

    assert output.splitlines() == [
        "Notices: 4 different",
        "  read as a card purchase: 1",
        "  read as a received Bizum: 1",
        "  read as nothing: 2, 1 of them holding an amount",
        "CaixaBank emails: 2, 1 of them read as a transfer made",
        "Texts: 36",
        "  keep a run of 10 or more digits after trim: 0",
        "  change when trimmed twice: 0",
        "Statements: 1 files",
        "  file 1: CaixaBank, cuenta, 3 lines",
        "    known shape: 2",
        "    writing their own day: 1",
        "    keep a run of 10 or more digits: 0",
    ]


def test_without_a_sample_folder_it_says_so(tmp_path: Path) -> None:
    assert "No .scratch/ here" in run_check(tmp_path).stdout
