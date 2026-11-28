from pydantic import BaseModel, Field

MAX_UNITS = 100_000


class RegisterLine(BaseModel):
    """One medicine heard in one utterance. `medicine_name` is None when the medicine
    is not in the catalogue; such lines are shown but never written."""

    medicine_name: str | None = None
    received: int = Field(0, ge=0, le=MAX_UNITS)
    issued: int = Field(0, ge=0, le=MAX_UNITS)
    wasted: int = Field(0, ge=0, le=MAX_UNITS)
    unit: str = ""
    raw_span: str = ""
    confidence: float = Field(0.9, ge=0, le=1)
    note: str | None = None
    before: int | None = None
    after: int | None = None

    @property
    def has_quantity(self) -> bool:
        return bool(self.received or self.issued or self.wasted)


class RegisterDraft(BaseModel):
    draft_id: str = ""
    facility_id: str
    facility_name: str = ""
    lines: list[RegisterLine]
    transcript: str
    language: str = "en-IN"
    parser: str = "rules"
    read_back: list[str] = Field(default_factory=list)


class CommittedLine(BaseModel):
    medicine_name: str
    received: int
    issued: int
    wasted: int
    before: int
    after: int
    days_before: float | None = None
    days_after: float | None = None


class CommitResult(BaseModel):
    draft_id: str
    facility_id: str
    facility_name: str
    lines: list[CommittedLine]
    skipped: list[str] = Field(default_factory=list)
    risk_before: str
    risk_after: str
    committed_at: str
    already_committed: bool = False


class DraftRequest(BaseModel):
    facility_id: str
    transcript: str = Field(min_length=1, max_length=1000)
    language: str | None = None


class CommitRequest(BaseModel):
    draft_id: str
    lines: list[RegisterLine] | None = None
