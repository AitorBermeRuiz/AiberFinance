"""The recurring area's request and response models: what its endpoints take and give."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.shared.bounds import PositiveCents

Frequency = Literal["monthly", "yearly"]


class RecurringPayment(BaseModel):
    id: int  # its rule's
    display_name: str  # the owner's name for it, else the text its rule looks for
    frequency: Frequency
    month: int | None  # yearly only: the month of the year it falls in
    day: int  # of the last charge, else as written
    amount_cents: int  # of the last charge, else as written
    category: str
    account: str | None  # of the last charge, else as written
    flat: bool  # its category points to an asset: the flat's
    # This month: expected, arrived, or missed (a statement of its account covers five
    # days past its day without the charge); none for a yearly payment outside its month.
    status: Literal["expected", "arrived", "missed"] | None
    arrival_day: int | None  # the day of its charge, when it arrived
    # When it arrived with another amount than the one before it: the one before.
    previous_amount_cents: int | None = None
    # Expected this month, with the amount and day the bank's advance notice gave.
    announced: bool = False


class RecurringChange(BaseModel):
    """What an upload did to a recurring payment: it did not arrive, or it arrived with
    another amount (previous_amount_cents)."""

    month: str
    display_name: str
    amount_cents: int
    previous_amount_cents: int | None


class Stop(BaseModel):
    """«Ya no lo pago»: not expected from this month on."""

    model_config = ConfigDict(extra="forbid")

    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")


class Totals(BaseModel):
    personal_cents: int
    flat_cents: int


class Recurring(BaseModel):
    month: str
    payments: list[RecurringPayment]  # the monthly ones, by day
    yearly: list[RecurringPayment]  # by their month: in no total
    totals: Totals  # of the monthly ones


class Marked(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frequency: Frequency


class NewRecurring(BaseModel):
    """A payment the system has not seen yet: expected from the month it is added."""

    model_config = ConfigDict(extra="forbid")

    match_text: str = Field(min_length=1, max_length=200)  # what its charge will bring
    display_name: str | None = Field(default=None, max_length=200)
    amount_cents: PositiveCents
    frequency: Frequency
    month: int | None = Field(default=None, ge=1, le=12)
    day: int = Field(ge=1, le=31)
    category: str
    account: str


class RecurringPatch(BaseModel):
    """What changes; what it leaves out stays. A null display name clears it."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=200)
    amount_cents: PositiveCents | None = None
    day: int | None = Field(default=None, ge=1, le=31)
    frequency: Frequency | None = None
    month: int | None = Field(default=None, ge=1, le=12)
    category: str | None = None
    account: str | None = None

    @model_validator(mode="after")
    def keeps_what_a_payment_needs(self) -> Self:
        if any(
            getattr(self, field) is None
            for field in self.model_fields_set
            & {"amount_cents", "day", "frequency", "category", "account"}
        ):
            raise ValueError("a recurring payment always has these")
        return self


class RepeatSuggestion(BaseModel):
    """«¿Se repite cada mes?» for a merchant and amount."""

    merchant: str  # as the latest charge wrote it
    amount_cents: int  # positive
    movement_id: int  # the latest charge: «Sí» marks it as repeating


class RepeatDismissal(BaseModel):
    """«No»: the merchant of the card the owner answers."""

    model_config = ConfigDict(extra="forbid")

    merchant: str
