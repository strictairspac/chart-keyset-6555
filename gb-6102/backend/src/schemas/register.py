from pydantic import BaseModel, field_validator

from src.utils.serial import canonical_json


class BackfillInput(BaseModel):
    records: list

    @field_validator("records")
    @classmethod
    def check_size(cls, records):
        if not records:
            raise ValueError("补录至少要有一条记录")
        if len(records) > 300:
            raise ValueError("一次补录最多 300 条")
        if len(canonical_json(records)) > 750_000:
            raise ValueError("补录数据不能超过 750 KB")
        return records


class VerdictEntry(BaseModel):
    status: str
    label: str
    reason: str
    restored: bool
    revokes: int | None
    revoked_by: list[int]


class BackfillResult(BaseModel):
    inserted: list[int]
    unchanged: list[int]
    rejudged: list[int]
    verdicts: dict[str, VerdictEntry]


class AcceptanceRow(BaseModel):
    seq: int
    issue_date: str
    chart: str
    notice: str
    revokes: int | None
    status: str
    reason: str


class Cursor(BaseModel):
    issue_date: str
    seq: int


class AcceptancePage(BaseModel):
    water: int
    size: int
    rows: list[AcceptanceRow]
    next: Cursor | None
    explanations: list[dict]
