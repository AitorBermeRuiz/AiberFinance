"""The changes area's request and response models: what its endpoints take and give."""

from pydantic import BaseModel


class Change(BaseModel):
    """What an operation that changes something answers: what undo will need."""

    change_id: int
    summary: str  # one Spanish sentence for the owner


class LoggedChange(BaseModel):
    id: int
    changed_at: str
    summary: str
    undone: bool
    is_undo: bool  # an undo cannot be undone: the owner redoes the change instead


class RecentChanges(BaseModel):
    changes: list[LoggedChange]
