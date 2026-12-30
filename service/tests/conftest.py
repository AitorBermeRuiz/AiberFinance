"""The API test harness: a fresh temporary store per test, driven through HTTP."""

import base64
import os
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import settings

from aiberfinance.ai.port import (
    AI,
    ExpenseQuestion,
    RefundQuestion,
    TemplateProposal,
    TemplateQuestion,
)
from aiberfinance.api import create_app
from aiberfinance.backups.backups import Backups
from aiberfinance.reminders.port import (
    DeviceExpired,
    InboxReminder,
    PushDevice,
    PushFailed,
    Reminder,
    SurplusReminder,
)

# The generated tests run inside `make check`, so by default they try the same examples on
# every run: a red push can always be reproduced. HYPOTHESIS_PROFILE=hunt tries many more,
# new ones each time, to look for a failure by hand.
settings.register_profile("check", derandomize=True, max_examples=40, deadline=None)
settings.register_profile("hunt", max_examples=2000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "check"))

CAPTURE_TOKEN = "test-capture-token"
DEMO_STARTUP_DATA = Path(__file__).parents[1] / "demo" / "startup.sql"
# Tests run on a fixed day: 5 November 2026, 13:00 in Madrid.
NOW = datetime(2026, 11, 5, 13, 0, tzinfo=ZoneInfo("Europe/Madrid"))
# Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
CARD_PURCHASE = (
    "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
    "SUPERMERCADO EJEMPLO ES."
)
# One of each other kind. No amount, nor what an expense has left, holds "0000" in
# cents, so the privacy test can look for the card's and the account's digits in every
# answer.
BIZUM_RECEIVED = "Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena"
# With no memo, its expense is guessed: the latest of the 3 days before where it fits.
BIZUM_NO_MEMO = BIZUM_RECEIVED.replace("por Cena", "por -")
BIZUM_PURCHASE = (
    "Te informamos de que acabas de realizar una compra con BIZUM de 47,35  EUR en "
    "TIENDA EJEMPLO S.L."
)
TRANSFER_MADE = (
    "Has realizado una transferencia inmediata por importe de 1234,56 EUR desde tu "
    "cuenta **0000 el 02-11-2026 16:40. +info: 91 0000000"
)
# Invented: no real notice of a refund to a card has been seen yet. It takes the shape
# of a card purchase; replace it with the bank's wording once one arrives.
CARD_REFUND = (
    "Openbank info: devolución en tu tarjeta **0000 el 04/11 10:15 por 59,90 EUR de "
    "ZAPATERIA EJEMPLO ES."
)
TRANSFER_RECEIVED = (
    "Transferencia de 260,00 EUR recibida en tu cuenta ***0000. Puedes configurar "
    'estos avisos a tu gusto desde el apartado "Notificaciones” en la web y app. '
    "+info: 900000000"
)
# Made-up alert email in the exact shape CaixaBank sends, as the workflow forwards it: its
# HTML body. Abridged: the real one has a longer head and far more hidden filler. The
# account ends in 987, which no amount here holds, so the privacy test can look for it.
CAIXABANK_TRANSFER = """<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
    <head>
        <meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
        <title>CaixaBank</title>
        <style type="text/css">body { margin: 0; } .font14 { font-size: 14px !important; }</style>
    </head>
<body bgcolor="#EFEFEF" style="background-color: #EFEFEF">
        <!--preheader2 oculto-->
        <!--[if !mso 9]><!-->
            <div style="mso-hide:all;">
                <span style="margin:0;padding: 0;font-size: 0;line-height: 0;" class="hiddenmobile">
                    &#847;&zwnj;&nbsp;&#847;&zwnj;&nbsp;&#847;&zwnj;&nbsp;&nbsp;&#847;&zwnj;&nbsp;&#847;&zwnj;&nbsp;&zwnj;
                    &nbsp;&#847;&zwnj;&nbsp;&#847;&zwnj;&nbsp;</span>
            </div>
            <!--<![endif]-->
                <!-- C&oacute;digo com&uacute;n entre NL y SV -->
                <table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#efefef">
                    <tr>
                        <td align="center" >
                            <table width="640" border="0" cellspacing="0" cellpadding="0" align="center" class="p100" bgcolor="#ffffff">
                                <tr>
                                    <td align="center">
                                        <table width="520" border="0" cellspacing="0" cellpadding="0" align="center" class="p90">
                                            <tr>
                                                <td align="center" width="100%" style="font-size:16px; line-height: 20px; font-weight: 700;" class="font14">
                                                    CaixaBank te informa
                                                </td>
                                            </tr>
                                            <tr>
                                                <td align="center" width="100%" style="font-size:40px; line-height: 48px; font-weight: 700" class="font35">
                                                <b> Aviso de transferencia</b>
                                                </td>
                                            </tr>
                                            <tr>
                                                <td align="center" width="100%" style="font-size:16px; line-height: 20px; padding: 30px 20px" class="font14 top20">
                                                    &nbsp;
                                                    <br>El 05-11-26 se ha realizado un CARGO de ahorro casa en la cuenta acabada en 987 por un importe de 260,00 EUR realizada por ANA LOPEZ GARCIA.
                                                    <br/><br/>
                                                    Recuerda que puedes gestionar la informaci&oacute;n de tus cuentas desde la app o la p&aacute;gina web de CaixaBankNow, tu banca digital.
                                                </td>
                                            </tr>
                                        </table>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
    <!-- END C&oacute;digo com&uacute;n entre NL y SV -->
    <table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#EFEFEF">
        <tr>
                        <td align="center" width="100%" style="font-size:12px; line-height: 14px; padding: 40px 0" class="font10">
                          Este correo proviene de una direcci&oacute;n que no admite respuestas. Por favor, no respondas a este mensaje.<br><br>
                        Te recordamos que CaixaBank nunca te solicitar&#225;, ni por correo electr&#243;nico ni en formularios, datos confidenciales como contrase&#241;as o n&#250;meros secretos.
                        </td>
        </tr>
    </table>
</body>
</html>
"""


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches a real AI, even when run with the owner's .env loaded."""
    for name in (
        "AIBERFINANCE_AI_PROVIDER",
        "AIBERFINANCE_AI_MODEL",
        "AIBERFINANCE_ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def store_path(tmp_path: Path) -> Path:
    return tmp_path / "store.db"


class FakeAI:
    """The external AI behind its port: records every question and answers `answer`
    for an expense, `refund` for an incoming payment and `template` for a statement, None when it does not know;
    with `fails` it raises, as a timed-out call would."""

    def __init__(self) -> None:
        self.answer: str | None = None
        self.refund: list[tuple[int, int]] | None = None
        self.template: TemplateProposal | None = None
        self.fails = False
        self.template_questions: list[TemplateQuestion] = []
        self.questions: list[ExpenseQuestion] = []
        self.refund_questions: list[RefundQuestion] = []

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        self.questions.append(question)
        if self.fails:
            raise TimeoutError("the fake AI does not answer")
        return self.answer

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        self.refund_questions.append(question)
        if self.fails:
            raise TimeoutError("the fake AI does not answer")
        return self.refund

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        self.template_questions.append(question)
        if self.fails:
            raise TimeoutError("the fake AI does not answer")
        return self.template


@pytest.fixture
def ai() -> FakeAI:
    return FakeAI()


class FakePush:
    """The push sender behind its port: records each reminder, the Inbox's as
    (endpoint, count) in `sent` and the surplus's in `surpluses`, also those that do not go
    out, to the endpoints in `expired` and in `failing`."""

    public_key = "made-up-public-key"

    def __init__(self) -> None:
        self.sent: list[tuple[str, int]] = []
        self.surpluses: list[tuple[str, SurplusReminder]] = []
        self.expired: set[str] = set()
        self.failing: set[str] = set()

    def send(self, device: PushDevice, reminder: Reminder) -> None:
        if isinstance(reminder, InboxReminder):
            self.sent.append((device.endpoint, reminder.count))
        else:
            self.surpluses.append((device.endpoint, reminder))
        if device.endpoint in self.expired:
            raise DeviceExpired
        if device.endpoint in self.failing:
            raise PushFailed("the fake push service does not answer")


# A device in the shape a browser gives it, with made-up keys.
def device(name: str = "iphone") -> dict[str, str]:
    return {
        "endpoint": f"https://web.push.apple.com/{name}",
        "p256dh": "B" + "A" * 86,
        "auth": "A" * 22,
    }


class Clock:
    """The service's clock in tests: NOW until a test moves it on."""

    def __init__(self) -> None:
        self.now = NOW

    def wait(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def push() -> FakePush:
    return FakePush()


@pytest.fixture
def service(store_path: Path, push: FakePush, clock: Clock) -> Iterator[TestClient]:
    """The service with two devices registered, looking at the faked clock all the time."""
    with TestClient(
        create_app(
            store_path,
            capture_token=CAPTURE_TOKEN,
            startup_data=DEMO_STARTUP_DATA,
            now=lambda: clock.now,
            push=push,
            look_every=0.005,
        )
    ) as api:
        for name in ("iphone", "mac"):
            assert api.post("/api/reminders/devices", json=device(name)).is_success
        yield api


def demo_app(
    store_path: Path,
    ai: AI | None = None,
    clock: Clock | None = None,
    owner_name: str = "",
    backups: Backups | None = None,
) -> FastAPI:
    """The service every test drives: the demo's start-up data and a clock that moves
    only when the test moves it."""
    moved = clock or Clock()
    return create_app(
        store_path,
        capture_token=CAPTURE_TOKEN,
        startup_data=DEMO_STARTUP_DATA,
        now=lambda: moved.now,
        ai=ai,
        owner_name=owner_name,
        backups=backups,
    )


@pytest.fixture
def api(store_path: Path, ai: FakeAI, clock: Clock) -> Iterator[TestClient]:
    with TestClient(demo_app(store_path, ai, clock)) as client:
        yield client


@pytest.fixture
def capture(api: TestClient, clock: Clock) -> Callable[..., httpx2.Response]:
    """Post a notice the way the workflow does: raw text and the token header. A minute
    passes after each, so the same notice posted again is a second movement, not the
    Shortcut firing twice."""

    def post(raw_text: str, source: str = "openbank") -> httpx2.Response:
        answer = api.post(
            "/api/capture/notices",
            json={"source": source, "raw_text": raw_text},
            headers={"X-Api-Token": CAPTURE_TOKEN},
        )
        clock.wait(60)
        return answer

    return post


# A made-up Openbank account statement in the exact shape the bank exports it: an HTML
# table with an .xls extension, in ISO-8859-1, newest line first, an empty cell after
# each one with data and the text padded with spaces. Abridged: the real one has a
# longer style block. The account number and the card's are long numbers that no
# amount or date here holds, so the privacy test can look for them.
OPENBANK_ACCOUNT_NUMBER = "0000 1111 22 3456789012"
# The card number ends like the demo debit card, **0000, as a purchase line names it.
OPENBANK_CARD_NUMBER = "4000123456780000"
_OPENBANK_HEAD = """
\t<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="es" lang="es"><head><STYLE type="text/css">
\t#CuerpoDetalle {{font-size:10pt;font-family:arial;}}
</STYLE><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" /></head><body><table><tr style="height:13pt;vertical-align:middle;margin-top:13.5pt"><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedTituloBorderBottom"><b><font id="CabeceraTitulo">Cuentas - 
\t\t\t\tMovimientos</font></b></td><td id="TDTituloSeparadorBorderBotton" /><td id="TDTituloBorderBotton" /><td id="TDTituloSeparadorBorderBotton" /><td id="TDTituloBorderBotton" /><td id="TDTituloSeparadorBorderBotton" /><td id="TDTituloBorderBotton" /><td id="TDTituloSeparadorBorderBotton" /><td id="TDTituloBorderBotton" /></tr><tr style="height:12.75pt;vertical-align:middle"><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td id="TDNoWrappedRight"><font id="CabeceraFechaDescarga">Fecha de descarga: <b>{downloaded}</b></font></td></tr><tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft"><font id="CabeceraCuerpo">Número de Cuenta:
\t\t\t\t</font></td><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft"><b><font id="CabeceraCuerpoNoCuenta">{account_number}</font></b></td><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr><td id="TDSeparadorInicial" /><font id="CabeceraCuerpo"><td id="TDNoWrappedLeft">Descripción:
\t\t\t\t\t</td><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft"><b>CUENTA NÓMINA OPEN                                </b></td></font><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr><td id="TDSeparadorInicial" /><font id="CabeceraCuerpo"><td id="TDNoWrappedLeft">Titular:
\t\t\t\t\t</td><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft"><b>LÓPEZ GARCÍA ANA</b></td></font><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr><td id="TDSeparadorInicial" /><font id="CabeceraCuerpo"><td id="TDNoWrappedLeft">Saldo:
\t\t\t\t\t</td><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft"><b>{balance} EUR</b></td></font><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr style="height:13.5pt"><td id="TDSeparadorInicial" /><td id="TDNoWrappedSubTituloBorderBottom"><font id="CabeceraSubTitulo"><b>Lista de Movimientos</b></font></td><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /></tr><tr><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /><td id="TDSeparadorInicial" /><td /></tr><tr style="height:12.75pt;vertical-align:middle"><td id="TDSeparadorInicial" /><td id="TDNoWrappedColCuerpoTituloBorderBottom" width="80"><font id="CuerpoDetalleTitulo"><b>Fecha Operación</b></font></td><td id="TDSeparadorInicial" /><td id="TDNoWrappedColCuerpoTituloBorderBottom" width="80"><font id="CuerpoDetalleTitulo"><b>Fecha Valor</b></font></td><td id="TDSeparadorInicial" /><td id="TDNoWrappedColCuerpoTituloBorderBottom" width="400"><font id="CuerpoDetalleTitulo"><b>Concepto</b></font></td><td id="TDSeparadorInicial" /><td id="TDNoWrappedColCuerpoTituloBorderBottom" width="100"><font id="CuerpoDetalleTitulo"><b>Importe</b></font></td><td id="TDSeparadorInicial" /><td id="TDNoWrappedColCuerpoTituloBorderBottom" width="100"><font id="CuerpoDetalleTitulo"><b>Saldo</b></font></td></tr>"""
_OPENBANK_LINE = """<tr style="height:15pt;vertical-align:middle"><td id="TDSeparadorInicial" /><td id="TDListadoBorderBottom" width="80" align="center"><font id="CuerpoDetalle">{booking}</font></td><td id="TDListadoBorderBottom" /><td id="TDListadoBorderBottom" width="80" align="center"><font id="CuerpoDetalle">{value}</font></td><td id="TDListadoBorderBottom" /><td id="TDListadoBorderBottom" width="400" align="left"><font id="CuerpoDetalle">{text:<100}</font></td><td id="TDListadoBorderBottom" /><td id="TDListadoBorderBottom" width="100" align="right"><font id="CuerpoDetalle">{amount}</font></td><td id="TDListadoBorderBottom" /><td id="TDListadoBorderBottom" width="100" align="right"><font id="CuerpoDetalle">{balance}</font></td></tr>"""
_OPENBANK_TAIL = """<tr style="height:13.5pt"><td id="TDSeparadorInicial" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /><td id="TDSubTituloSeparadorBorderBotton" /><td id="TDSubTituloBorderBotton" /></tr></table></body></html>
"""


def card_purchase_line(
    day: str, merchant: str, amount: str, balance: str
) -> tuple[str, ...]:
    """A debit card purchase as an Openbank account file writes it: booked and valued two
    days after the real day, which its text carries. day: 'DD/MM/YYYY'."""
    d, m, y = day.split("/")
    booked = f"{int(d) + 2:02d}/{m}/{y}"
    text = (
        f"Apple pay: COMPRA EN {merchant}, CON LA TARJETA : {OPENBANK_CARD_NUMBER} "
        f"EL {y}-{m}-{d}"
    )
    return (booked, booked, text, amount, balance)


def openbank_account_file(
    *lines: tuple[str, ...], downloaded: str = "05/11/2026 9:30h"
) -> bytes:
    """lines, newest first as the bank writes them: (operation day, value day, text,
    amount, balance after it), dates 'DD/MM/YYYY' and amounts '-1.087,30'."""
    balance = lines[0][4] if lines else "0,00"
    rows = "".join(
        _OPENBANK_LINE.format(
            booking=booking, value=value, text=text, amount=amount, balance=after
        )
        for booking, value, text, amount, after in lines
    )
    head = _OPENBANK_HEAD.format(
        downloaded=downloaded, account_number=OPENBANK_ACCOUNT_NUMBER, balance=balance
    )
    return (head + rows + _OPENBANK_TAIL).encode("iso-8859-1")


def upload(
    api: TestClient, *files: tuple[str, bytes], load_before_start: bool = False
) -> httpx2.Response:
    """Upload statement files as the web does: each one's name and its bytes in base64.
    load_before_start: also their lines from before the start date."""
    return api.post(
        "/api/statements",
        json={
            "files": [
                {
                    "name": name,
                    "content": base64.b64encode(content).decode(),
                    "load_before_start": load_before_start,
                }
                for name, content in files
            ]
        },
    )


Capture = Callable[..., httpx2.Response]
# The tests' day is 5 November 2026; CARD_PURCHASE is 12,40 EUR on the 3rd.
MERCHANT = "SUPERMERCADO EJEMPLO ES"


def purchase(capture: Capture, day: str, merchant: str, amount: str) -> int:
    notice = (
        CARD_PURCHASE.replace("03/11", day)
        .replace(MERCHANT, merchant)
        .replace("12,40", amount)
    )
    return int(capture(notice).json()["movement_id"])


def mark(api: TestClient, movement_id: int, frequency: str = "monthly") -> Any:
    answer = api.post(
        f"/api/movements/{movement_id}/recurring", json={"frequency": frequency}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def add(api: TestClient, **fields: Any) -> Any:
    body = {
        "match_text": "GIMNASIO EJEMPLO",
        "display_name": "Gimnasio",
        "amount_cents": 3500,
        "frequency": "monthly",
        "day": 10,
        "category": "Ocio",
        "account": "Openbank",
    } | fields
    answer = api.post("/api/recurring", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def recurring(api: TestClient, month: str) -> dict[str, Any]:
    answer = api.get("/api/recurring", params={"month": month})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body
