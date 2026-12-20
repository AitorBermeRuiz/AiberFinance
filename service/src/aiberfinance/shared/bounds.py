"""The numbers a caller may send, bounded once: every operation takes these types, so a
new one inherits the bounds and none hands the store a number it cannot keep."""

from typing import Annotated

from pydantic import Field

# Ten thousand million euros: far above any real amount, and small enough that no sum
# of amounts leaves the 64-bit integer SQLite keeps.
MAX_CENTS = 10**12

DATED_MONTH = r"^[1-9]\d{3}-(0[1-9]|1[0-2])$"  # 'YYYY-MM' with days: year 0 has none
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"  # 'YYYY-MM'

# A row of the store: SQLite numbers them from 1 up to its largest integer.
Id = Annotated[int, Field(ge=1, le=2**63 - 1)]
# Signed, as a movement's amount: negative = money out.
Cents = Annotated[int, Field(ge=-MAX_CENTS, le=MAX_CENTS)]
NonNegativeCents = Annotated[int, Field(ge=0, le=MAX_CENTS)]
PositiveCents = Annotated[int, Field(gt=0, le=MAX_CENTS)]
