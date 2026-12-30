"""What a statement line says in its bank's words: the movement it holds, the day it joins
around, and whether it can be a transfer."""

from datetime import date
from typing import Any

from aiberfinance.statements.banks import caixabank_lines, openbank_lines
from aiberfinance.statements.banks.openbank_lines import LineShape
from aiberfinance.statements.statement_reader import ReadLine
from aiberfinance.store import Store

# The banks whose line shapes are read: each module's read_line, names_it and
# says_no_transfer.
BANKS = {"openbank": openbank_lines, "caixabank": caixabank_lines}


def read_movement_line(
    store: Store, bank: str, account_id: int, line: ReadLine, card_id: int | None
) -> dict[str, Any]:
    """What the store keeps of a line, the day it joins around and, under 'movement',
    what a movement made from it holds. Only the line shapes of the banks in BANKS
    are known; any other line is its whole text, dated by the statement."""
    reads = BANKS[bank].read_card_line if card_id and bank in BANKS else None
    reads = reads or (BANKS[bank].read_line if bank in BANKS else None)
    shape = reads(line.raw_text) if reads else None
    if shape is None:  # the text names a merchant when money goes out, else says why
        shape = (
            LineShape(merchant=line.text)
            if line.amount_cents < 0
            else LineShape(memo=line.text)
        )
    day = shape.day or date.fromisoformat(line.value_date or line.booking_date)
    card = shape.card_last4 and store.card_by_last4(bank, shape.card_last4)
    stored = {k: v for k, v in vars(line).items() if k != "raw_text"}
    return stored | {
        "kind": shape.kind or "normal",  # a settlement or a top-up has no movement
        "day": day.isoformat(),
        "movement": {
            # The card only when it pays from this account: a guess could be another's.
            "card_id": card_id or (card[0] if card and card[1] == account_id else None),
            "day": day,
            "merchant": shape.merchant,
            "contact": shape.contact,
            "memo": shape.memo,
            "bizum_sent": shape.bizum_sent,
            "cash": shape.cash,
            "no_transfer": says_no_transfer(bank, line.text),
        },
    }


def says_no_transfer(bank: str, text: str) -> bool:
    """Whether a stored line's text says it is something else than a transfer."""
    return bank in BANKS and BANKS[bank].says_no_transfer(text)


def stored_line(store: Store, line: dict[str, Any]) -> dict[str, Any]:
    """A stored line as an upload takes it, with its id. Stored, the text is trimmed:
    it is read as the bank wrote it, bar a card's number."""
    read = ReadLine(
        **{k: line[k] for k in ReadLine.__dataclass_fields__ if k != "raw_text"},
        raw_text=line["text"],
    )
    return read_movement_line(
        store, line["bank"], line["account_id"], read, line["card_id"]
    ) | {
        "id": line["id"],
        "account_id": line["account_id"],
    }
