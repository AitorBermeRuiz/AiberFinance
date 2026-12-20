"""The notice reader, moved from the previous bot with its tests and grown to every kind
of Openbank notice that is a movement, and to CaixaBank's alert emails.

Made-up data in the real shape of Openbank's notices and CaixaBank's emails.
"""

from datetime import UTC, date, datetime

import pytest
from conftest import CAIXABANK_TRANSFER, CARD_PURCHASE

from aiberfinance.capture.notice_reader import (
    AdvanceNotice,
    NoticeMovement,
    read_email,
    read_notice,
)

RECEIVED = datetime(2026, 10, 24, 18, 20)


@pytest.mark.parametrize(
    ("text", "time", "amount_cents", "merchant"),
    [
        (
            "Openbank info: pago con tu tarjeta **0000 el 24/10 18:18 por 16,99 EUR en "
            "WWW.TIENDA-EJEMPLO.COM  LU.",
            "18:18",
            1699,
            "WWW.TIENDA-EJEMPLO.COM LU",
        ),
        (
            "Openbank info: pago con tu tarjeta **0000 el 24/10 13:56 por 10,65 EUR en "
            "SUPERMERCADO EJEMPLO CIUDAD EJEMP ES.",
            "13:56",
            1065,
            "SUPERMERCADO EJEMPLO CIUDAD EJEMP ES",
        ),
        (
            "Openbank info: pago con tu tarjeta **0000 el 24/10 12:36 por 4,99 EUR en "
            "SERVICIO.EJEMPLO/BILL CORK IE.",
            "12:36",
            499,
            "SERVICIO.EJEMPLO/BILL CORK IE",
        ),
    ],
)
def test_a_card_purchase_reads_its_day_time_amount_merchant_and_card(
    text: str, time: str, amount_cents: int, merchant: str
) -> None:
    assert read_notice(text, RECEIVED) == NoticeMovement(
        date=date(2026, 10, 24),
        time=time,
        amount_cents=-amount_cents,
        merchant=merchant,
        card_last4="0000",
    )


def test_a_refund_to_a_card_reads_like_a_purchase_with_money_in() -> None:
    # Invented: no real notice of a refund to a card has been seen yet.
    text = (
        "Openbank info: devolución en tu tarjeta **0000 el 23/10 10:15 por 59,90 EUR "
        "de ZAPATERIA EJEMPLO ES."
    )

    assert read_notice(text, RECEIVED) == NoticeMovement(
        date=date(2026, 10, 23),
        time="10:15",
        amount_cents=5990,
        merchant="ZAPATERIA EJEMPLO ES",
        card_last4="0000",
    )


@pytest.mark.parametrize(
    ("text", "memo"),
    [
        ("Has recibido un Bizum de 7,00  EUR de Ana López G. por Cena", "Cena"),
        # An empty memo: the bank writes a dash, or "Bizum de" and the contact's name.
        ("Has recibido un Bizum de 7,00  EUR de Ana López G. por -", None),
        (
            "Has recibido un Bizum de 7,00  EUR de Ana López G. por Bizum de Ana lopez",
            None,
        ),
        (
            "Has recibido un Bizum de 7,00  EUR de Ana López G. por Bizum de la cena",
            "Bizum de la cena",
        ),
    ],
)
def test_a_received_bizum_is_dated_when_it_arrived(text: str, memo: str | None) -> None:
    assert read_notice(text, datetime(2026, 10, 24, 18, 12, 37)) == NoticeMovement(
        date=date(2026, 10, 24),
        time="18:12",
        amount_cents=700,
        contact="Ana López G.",
        memo=memo,
    )


@pytest.mark.parametrize(
    ("written", "day"),
    [
        ("03/11 13:45", date(2026, 11, 3)),
        ("3/11 13:45", date(2026, 11, 3)),  # a one-digit day
        ("3/2 13:45", date(2026, 2, 3)),  # and month
        ("2026-11-03 13:45", date(2026, 11, 3)),
        ("2025-12-30 13:45", date(2025, 12, 30)),  # the year it writes, not a guess
    ],
)
def test_a_card_purchase_reads_every_date_form_openbank_writes(
    written: str, day: date
) -> None:
    text = (
        f"Openbank info: pago con tu tarjeta **0000 el {written} por 5,00 EUR en "
        "BAR EJEMPLO ES."
    )
    parsed = read_notice(text, datetime(2026, 11, 5, 13, 0))
    assert isinstance(parsed, NoticeMovement)
    assert (parsed.date, parsed.time) == (day, "13:45")


def test_a_bizum_purchase_is_an_expense_at_a_merchant_dated_when_it_arrived() -> None:
    text = (
        "Te informamos de que acabas de realizar una compra con BIZUM de 47,35  EUR en "
        "TIENDA EJEMPLO S.L."
    )
    assert read_notice(text, datetime(2026, 11, 6, 9, 14, 12)) == NoticeMovement(
        date=date(2026, 11, 6),
        time="09:14",
        amount_cents=-4735,
        merchant="TIENDA EJEMPLO S.L",
    )


@pytest.mark.parametrize(
    "text",
    [
        "Has realizado una transferencia inmediata por importe de 1250,00 EUR desde tu "
        "cuenta **0000 el 02-11-2026 16:40. +info: 91 0000000",
        "Has realizado una transferencia inmediata por importe de 1250,00 EUR desde tu "
        "cuenta **0000 el 02-11-2026 16:40. ",
    ],
)
def test_a_transfer_made_is_an_expense_on_the_day_it_writes(text: str) -> None:
    # It says neither where the money went nor what for.
    assert read_notice(text, datetime(2026, 11, 3, 9, 0)) == NoticeMovement(
        date=date(2026, 11, 2), time="16:40", amount_cents=-125000
    )


def test_a_received_transfer_is_an_income_dated_when_it_arrived() -> None:
    # It says neither who sent it nor what for.
    # Its quotes are mismatched, as the bank writes them.
    text = (
        "Transferencia de 260,00 EUR recibida en tu cuenta ***0000. Puedes configurar "
        'estos avisos a tu gusto desde el apartado "Notificaciones” en la web y app. '
        "+info: 900000000"
    )
    assert read_notice(text, datetime(2026, 11, 4, 19, 5)) == NoticeMovement(
        date=date(2026, 11, 4), time="19:05", amount_cents=26000
    )


def test_a_contact_with_one_initial_loses_the_dot_of_the_missing_one() -> None:
    text = "Has recibido un Bizum de 18,00  EUR de LUIS PEREZ M. . por agua"
    parsed = read_notice(text, RECEIVED)
    assert isinstance(parsed, NoticeMovement)
    assert (parsed.contact, parsed.memo) == ("LUIS PEREZ M.", "agua")


def test_a_purchase_written_in_december_and_received_in_january_is_last_year() -> None:
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 31/12 23:59 por 5,00 EUR en "
        "BAR EJEMPLO ES."
    )
    parsed = read_notice(text, datetime(2027, 1, 1, 0, 1))
    assert isinstance(parsed, NoticeMovement)
    assert parsed.date == date(2026, 12, 31)


def test_a_purchase_dated_just_after_its_arrival_is_this_year() -> None:
    # The phone's clock can run a minute behind the bank's around midnight.
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 06/11 00:01 por 5,00 EUR en "
        "BAR EJEMPLO ES."
    )
    parsed = read_notice(text, datetime(2026, 11, 5, 23, 59))
    assert isinstance(parsed, NoticeMovement)
    assert parsed.date == date(2026, 11, 6)


def test_an_arrival_time_with_a_zone_is_read_in_madrid_time() -> None:
    text = "Has recibido un Bizum de 7,00  EUR de Ana López G. por Cena"
    parsed = read_notice(text, datetime(2026, 10, 24, 22, 12, tzinfo=UTC))
    assert isinstance(parsed, NoticeMovement)
    assert (parsed.date, parsed.time) == (date(2026, 10, 25), "00:12")


@pytest.mark.parametrize(
    "tail",
    [". +info: 900 000 000 o 910 000 000", ".", ""],  # the bank does not always add it
)
def test_a_direct_debit_advance_notice_reads_its_issuer_amount_and_day(
    tail: str,
) -> None:
    text = (
        "Te informamos de que recibirás un cargo por importe de 1.054,90 EUR de RENTING "
        f"EJEMPLO S.A. en tu cuenta acabada en  ***0000 el día 2026-11-16{tail}"
    )
    assert read_notice(text, RECEIVED) == AdvanceNotice(
        "RENTING EJEMPLO S.A.", -105490, date(2026, 11, 16)
    )


def test_an_amount_with_thousands_reads_to_whole_cents() -> None:
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 24/10 18:18 por 1.234,56 EUR en "
        "TIENDA EJEMPLO ES."
    )
    parsed = read_notice(text, RECEIVED)
    assert isinstance(parsed, NoticeMovement)
    assert parsed.amount_cents == -123456


@pytest.mark.parametrize(
    "text",
    [
        "Tu código de verificación es 000000",
        "",
        "Openbank info: tu tarjeta ha sido bloqueada",
        # The shape of a card purchase, but no such day.
        "Openbank info: pago con tu tarjeta **0000 el 31/02 10:00 por 5,00 EUR en "
        "BAR EJEMPLO ES.",
        # No such time.
        "Openbank info: pago con tu tarjeta **0000 el 03/11 25:99 por 5,00 EUR en "
        "BAR EJEMPLO ES.",
        # Nothing paid: no movement can be zero.
        "Openbank info: pago con tu tarjeta **0000 el 03/11 10:00 por 0,00 EUR en "
        "BAR EJEMPLO ES.",
        # More money than the store keeps in one amount.
        "Openbank info: pago con tu tarjeta **0000 el 03/11 10:00 por "
        "10000000000,01 EUR en BAR EJEMPLO ES.",
        "Has recibido un Bizum de 99999999999999999999,00  EUR de Ana López G. por Cena",
        # A direct debit announced for a day that does not exist.
        "Te informamos de que recibirás un cargo por importe de 54,90 EUR de RENTING "
        "EJEMPLO S.A. en tu cuenta acabada en ***0000 el día 2026-02-30.",
    ],
)
def test_any_other_text_reads_to_nothing(text: str) -> None:
    assert read_notice(text, RECEIVED) is None


def test_a_caixabank_transfer_alert_is_a_transfer_made_at_the_time_it_arrived() -> None:
    # The email writes the day, with a two-digit year, and no time.
    assert read_email(
        CAIXABANK_TRANSFER, datetime(2026, 11, 5, 20, 31)
    ) == NoticeMovement(
        date=date(2026, 11, 5),
        time="20:31",
        amount_cents=-26000,
        contact="ANA LOPEZ GARCIA",
        memo="ahorro casa",
    )


def test_an_alert_amount_with_thousands_reads_to_whole_cents() -> None:
    email = CAIXABANK_TRANSFER.replace("260,00", "1.260,00")
    movement = read_email(email, RECEIVED)
    assert movement is not None
    assert movement.amount_cents == -126000


def test_a_letter_an_alert_writes_as_an_html_entity_is_read_as_the_letter() -> None:
    email = CAIXABANK_TRANSFER.replace("ahorro casa", "pago a&ntilde;o")
    movement = read_email(email, RECEIVED)
    assert movement is not None
    assert movement.memo == "pago año"


@pytest.mark.parametrize(
    "email",
    [
        # Money in: no sample of one has been seen yet.
        CAIXABANK_TRANSFER.replace("CARGO", "ABONO"),
        # Another kind of alert.
        CAIXABANK_TRANSFER.replace("Aviso de transferencia", "Aviso de compra"),
        CAIXABANK_TRANSFER.replace("05-11-26", "31-02-26"),  # no such day
        CAIXABANK_TRANSFER.replace("260,00", "0,00"),  # nothing paid
        # An alert quoted below another email's own text is not that email's.
        CAIXABANK_TRANSFER.replace(
            "<!--preheader2 oculto-->", "<h1>Aviso de compra</h1><blockquote>"
        ),
        CARD_PURCHASE,  # an Openbank notice is no email
    ],
)
def test_any_other_email_reads_to_nothing(email: str) -> None:
    assert read_email(email, RECEIVED) is None
