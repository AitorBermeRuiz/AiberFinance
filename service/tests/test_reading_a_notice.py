"""The notice reader, moved from the previous bot with its tests.

Made-up data in the real shape of Openbank's notices.
"""

from datetime import UTC, date, datetime

import pytest

from aiberfinance.notice_reader import BizumReceived, CardPurchase, read_notice

RECEIVED = datetime(2026, 10, 24, 18, 20)


@pytest.mark.parametrize(
    ("text", "time", "amount_cents", "merchant"),
    [
        (
            "Openbank info: pago con tu tarjeta **0000 el 24/10 18:18 por 14,99 EUR en "
            "WWW.TIENDA-EJEMPLO.COM  LU.",
            "18:18",
            1499,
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
            "Openbank info: pago con tu tarjeta **0000 el 24/10 12:36 por 2,99 EUR en "
            "SERVICIO.EJEMPLO/BILL CORK IE.",
            "12:36",
            299,
            "SERVICIO.EJEMPLO/BILL CORK IE",
        ),
    ],
)
def test_a_card_purchase_reads_its_day_time_amount_merchant_and_card(
    text: str, time: str, amount_cents: int, merchant: str
) -> None:
    assert read_notice(text, RECEIVED) == CardPurchase(
        date=date(2026, 10, 24),
        time=time,
        amount_cents=amount_cents,
        merchant=merchant,
        card_last4="0000",
    )


@pytest.mark.parametrize(
    ("text", "memo"),
    [
        ("Has recibido un Bizum de 1,00  EUR de Ana López G. por Cena", "Cena"),
        (
            "Has recibido un Bizum de 1,00  EUR de Ana López G. por Bizum de Ana lopez",
            "Bizum de Ana lopez",
        ),
    ],
)
def test_a_received_bizum_is_dated_when_it_arrived(text: str, memo: str) -> None:
    assert read_notice(text, datetime(2026, 10, 24, 18, 12, 37)) == BizumReceived(
        date=date(2026, 10, 24),
        time="18:12",
        amount_cents=100,
        contact="Ana López G.",
        memo=memo,
    )


def test_a_purchase_written_in_december_and_received_in_january_is_last_year() -> None:
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 31/12 23:59 por 5,00 EUR en "
        "BAR EJEMPLO ES."
    )
    parsed = read_notice(text, datetime(2027, 1, 1, 0, 1))
    assert isinstance(parsed, CardPurchase)
    assert parsed.date == date(2026, 12, 31)


def test_a_purchase_dated_just_after_its_arrival_is_this_year() -> None:
    # The phone's clock can run a minute behind the bank's around midnight.
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 06/11 00:01 por 5,00 EUR en "
        "BAR EJEMPLO ES."
    )
    parsed = read_notice(text, datetime(2026, 11, 5, 23, 59))
    assert isinstance(parsed, CardPurchase)
    assert parsed.date == date(2026, 11, 6)


def test_an_arrival_time_with_a_zone_is_read_in_madrid_time() -> None:
    text = "Has recibido un Bizum de 1,00  EUR de Ana López G. por Cena"
    parsed = read_notice(text, datetime(2026, 10, 24, 22, 12, tzinfo=UTC))
    assert isinstance(parsed, BizumReceived)
    assert (parsed.date, parsed.time) == (date(2026, 10, 25), "00:12")


def test_an_amount_with_thousands_reads_to_whole_cents() -> None:
    text = (
        "Openbank info: pago con tu tarjeta **0000 el 24/10 18:18 por 1.234,56 EUR en "
        "TIENDA EJEMPLO ES."
    )
    parsed = read_notice(text, RECEIVED)
    assert isinstance(parsed, CardPurchase)
    assert parsed.amount_cents == 123456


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
    ],
)
def test_any_other_text_reads_to_nothing(text: str) -> None:
    assert read_notice(text, RECEIVED) is None
