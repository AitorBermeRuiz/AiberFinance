"""The movements area's request and response models: what its endpoints take and give."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.rules.proposals import reason
from aiberfinance.shared.bounds import Cents


class Split(BaseModel):
    amount_cents: int
    kind: str
    # A refund's, the expense category it pays back; none when it counts in its expense's.
    category: str | None
    refund_of: int | None  # a refund's expense, when it pays back one
    # An income's: what paid it. Only an income in Rentas has one: the others say nothing.
    asset: str | None = Field(default=None, exclude_if=lambda asset: asset is None)


class Alternative(BaseModel):
    category: str


class AlternativePart(BaseModel):
    amount_cents: int
    refund_of: int | None  # the expense it pays back
    category: str | None  # else, its income category


class SplitAlternative(BaseModel):
    parts: list[AlternativePart]


class MovementProposal(BaseModel):
    """What the code, or else the AI, proposed, as proposed: the owner's choice is in
    the splits."""

    basis: str
    reason: str  # one Spanish sentence
    # The AI's, when it differs: an expense's category, or the parts of money in.
    alternative: Alternative | SplitAlternative | None


class Transfer(BaseModel):
    pair_id: int  # the other side
    other_account: str
    direction: Literal["out", "in"]  # this side's: money out of or into its account
    side: Literal["captured", "created"]  # created by the app, as ADR 0003 says


class Movement(BaseModel):
    id: int
    account: str
    card: str | None  # the card's name; its last four digits never leave the store
    date: str
    time: str | None
    amount_cents: int
    # The notice's amount, when joining its statement line corrected it to amount_cents.
    notice_amount_cents: int | None
    merchant: str | None
    contact: str | None
    memo: str | None
    status: str
    note: str | None  # the owner's, when choosing
    splits: list[Split]  # none for a transfer side
    transfer: Transfer | None
    proposal: MovementProposal | None  # none for history entered without one
    # An expense's: what its refunds pay back, pending ones too, and what is left.
    refunded_cents: int | None
    remaining_cents: int | None
    # An expense marked expected refund: the amount expected back, kept once collected,
    # and what of it is still owed.
    expected_refund_cents: int | None
    owed_cents: int | None
    reconciled: bool  # a statement line has joined it
    recurring: bool  # an expense a recurring payment's rule classifies (the ↻ mark)
    # The owner's name for the merchant, from its rule; «Total de Sheets» on one.
    display_name: str | None

    @classmethod
    def from_store(cls, row: dict[str, Any]) -> "Movement":
        proposed = row["proposal"]
        if proposed is not None:
            alternative: Alternative | SplitAlternative | None = None
            if proposed["alternative"]:
                alternative = Alternative(category=proposed["alternative"])
            elif proposed["ai_parts"]:
                alternative = SplitAlternative(parts=proposed["ai_parts"])
            proposed = MovementProposal(
                basis=proposed["basis"],
                reason=reason(
                    proposed["basis"],
                    proposed["category"],
                    row["merchant"],
                    row["memo"],
                    proposed["refund_of"],
                    proposed["refund_merchant"],
                    proposed["other_account"],
                    bool(proposed["ai_failed"]),
                    proposed["kind"] == "refund",
                ),
                alternative=alternative,
            )
        refunded = row["refunded_cents"]
        remaining = None if refunded is None else -row["amount_cents"] - refunded
        return cls.model_validate(
            row | {"proposal": proposed, "remaining_cents": remaining}
        )


class StatementLineRef(BaseModel):
    """The line of the bank's statement joined to a movement."""

    text: str
    booking_date: str
    value_date: str | None


class Refund(BaseModel):
    """A payment received that pays back part of an expense."""

    movement_id: int
    date: str
    amount_cents: int
    who: str | None  # its contact or memo


class MovementDetail(Movement):
    statement_line: StatementLineRef | None
    refunds: list[Refund]  # on an expense: what paid it back, pending ones too


class HandEntry(BaseModel):
    """What the owner types with "+". A chosen category confirms it; without one it
    waits in the inbox with a proposal."""

    model_config = ConfigDict(extra="forbid")

    account: str
    amount_cents: Cents
    date: date
    memo: str | None = Field(default=None, max_length=500)
    category: str | None = None
    asset: str | None = None  # of income in Rentas: what paid it
