"""Trimming is below the API on purpose: statement lines will be recognised by their
trimmed text, so its exact output is pinned here (ADR 0009)."""

import pytest

from aiberfinance.shared.trimming import trim


@pytest.mark.parametrize(
    ("text", "trimmed"),
    [
        # Card numbers: grouped as a card statement writes them, or in one run.
        (
            "No de Tarjeta: 4000 1234 5678 9010 Tipo de tarjeta",
            "No de Tarjeta: Tipo de tarjeta",
        ),
        (
            "COMPRA EN TIENDA EJEMPLO, CON LA TARJETA : 4000123456789010 EL 2026-11-03",
            "COMPRA EN TIENDA EJEMPLO, CON LA TARJETA : EL 2026-11-03",
        ),
        # IBANs, in the groupings the banks use, and an account in the old CCC form.
        ("cuenta ES00 0000 1111 2222 3333 4444 (CCC)", "cuenta (CCC)"),
        (
            "cuenta de cargo: ES00 00001111222233334444 Limite",
            "cuenta de cargo: Limite",
        ),
        ("CCC: 0000 1111 22 33 4444555566", "CCC:"),
        # A long number written right against letters: the letters stay.
        ("TIENDA EJEMPLO REF00001111222 ES", "TIENDA EJEMPLO REF ES"),
        ("CARGO 4000123456789010EUR", "CARGO EUR"),
        # A phone number goes with its "+": a merchant may write it in its name.
        ("TIENDA EJEMPLO +00000000000 LU", "TIENDA EJEMPLO LU"),
        # An amount, a date or a time next to a long number is not part of it.
        ("25,00 4000 1234 5678 9010", "25,00"),
        ("03/11/2026 4000 1234 5678 9010", "03/11/2026"),
        ("13:45 4000123456789010", "13:45"),
        ("TARJETA 4000 1234 5678 9010 25,00 EUR", "TARJETA 25,00 EUR"),
        ("TARJETA 4000 1234 5678 9010 2026-11-03", "TARJETA 2026-11-03"),
        ("TARJETA 4000123456789010 13:45", "TARJETA 13:45"),
        # A credit card's contract and a loan's number.
        ("TARJETA DE CREDITO 0000 1111 222 3333444", "TARJETA DE CREDITO"),
        ("PRES.00001111222", "PRES."),
        # Spanish tax ids: NIF, NIE and CIF.
        ("TITULAR 00000000T Y OTRO", "TITULAR Y OTRO"),
        ("NIE X0000000T", "NIE"),
        ("EMPRESA EJEMPLO S.L. B00000000", "EMPRESA EJEMPLO S.L."),
        # A tax id in lowercase, with dots or with a space before its letter.
        ("nif 00000000t", "nif"),
        ("NIF 00.000.000-T", "NIF"),
        ("NIF 00000000 T", "NIF"),
        # A mandate reference goes with its label; what follows it stays.
        (
            "RECIBO EMPRESA EJEMPLO S.A. REF. MANDATO 0000ABCD1111",
            "RECIBO EMPRESA EJEMPLO S.A.",
        ),
        (
            "RECIBO EMPRESA EJEMPLO S.A. REF. MANDATO 0000ABCD1111 25,00 EUR",
            "RECIBO EMPRESA EJEMPLO S.A. 25,00 EUR",
        ),
        ("RECIBO REF. MANDATO 00000000T TIENDA24 ES", "RECIBO TIENDA24 ES"),
        # A reference whose digits are split by letters goes whole: the second word of a
        # mandate reference, with its label or without it.
        (
            "RECIBO EMPRESA EJEMPLO S.A. Nº RECIBO 0000 1111 222 ABCDEFG "
            "REF. MANDATO 00000000T 0000111A222333",
            "RECIBO EMPRESA EJEMPLO S.A. Nº RECIBO ABCDEFG",
        ),
        (
            "RECIBO EMPRESA EJEMPLO S.A. Nº RECIBO ABCDEFG 0000111A222333",
            "RECIBO EMPRESA EJEMPLO S.A. Nº RECIBO ABCDEFG",
        ),
        # Also when one of its runs is long on its own: the rest does not stay behind.
        ("RECIBO EMPRESA EJEMPLO 0000111122A3333", "RECIBO EMPRESA EJEMPLO"),
    ],
)
def test_account_card_tax_and_mandate_numbers_are_cut(text: str, trimmed: str) -> None:
    assert trim(text) == trimmed


@pytest.mark.parametrize(
    "text",
    [
        "SUPERMERCADO EJEMPLO ES",
        "BIZUM DE Ana López G. CONCEPTO Cena 25,00",
        "PAGO 1.234,56 EUR EL 2026-11-03 13:45 03/11/2026",
        "CALLE EJEMPLO 12 2 PEDIDO 123456789",  # short numbers and nine digits
        "Openbank info: pago con tu tarjeta **0000",
    ],
)
def test_the_rest_of_the_text_is_kept(text: str) -> None:
    assert trim(text) == text


@pytest.mark.parametrize(
    ("text", "trimmed"),
    [
        (
            "TRANSFERENCIA DE ES00 0000 1111 2222 3333 4444, NIF 00000000T, "
            "CONCEPTO Cena",
            "TRANSFERENCIA DE , NIF , CONCEPTO Cena",
        ),
        # The word after a cut mandate reference is not a reference.
        ("REF. MANDATO 0000ABCD1111 TIENDA24 EJEMPLO", "TIENDA24 EJEMPLO"),
        # Two short numbers a cut brings together make a long one, cut too.
        ("PEDIDO 12345 00000000T 67890", "PEDIDO"),
    ],
)
def test_trimming_a_trimmed_text_changes_nothing(text: str, trimmed: str) -> None:
    assert trim(text) == trimmed
    assert trim(trimmed) == trimmed
