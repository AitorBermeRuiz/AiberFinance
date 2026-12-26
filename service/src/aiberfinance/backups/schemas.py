"""The backups area's request and response models: what its endpoints take and give."""

from pydantic import BaseModel, ConfigDict, Field


class UploadedBackup(BaseModel):
    """A backup the workflow engine uploaded and found equal when it downloaded it back."""

    model_config = ConfigDict(extra="forbid")

    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")  # of the encrypted file, as it is


class ConfirmedBackup(BaseModel):
    backup: str  # its file name


class BackupReminder(BaseModel):
    """A card of the Inbox about the backups."""

    # The day of the last confirmed backup, or of the last restore test; None before one.
    last: str | None
