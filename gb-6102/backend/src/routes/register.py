from fastapi import APIRouter, Depends, Query

from src.config.resources import engine
from src.controllers.access import identity, operator
from src.controllers.register import backfill
from src.schemas.register import AcceptancePage, BackfillInput, BackfillResult, Cursor
from src.services import acceptance, cases

router = APIRouter(prefix="/cases/{case_id}", tags=["Errata"])


@router.post("/backfill", response_model=BackfillResult, status_code=201)
def backfill_records(case_id: int, form: BackfillInput, user=Depends(operator)):
    return backfill(case_id, form, user)


@router.get("/acceptance", response_model=AcceptancePage, dependencies=[Depends(identity)])
def acceptance_page(
    case_id: int,
    cursor_date: str | None = Query(default=None),
    cursor_seq: int | None = Query(default=None),
    size: int = Query(default=2, ge=1, le=50),
):
    cursor = {"issue_date": cursor_date, "seq": cursor_seq} if cursor_date and cursor_seq is not None else None
    with engine.connect() as db:
        case = cases.get(db, case_id)
        return acceptance.acceptance_page(db, case_id, case["payload"], cursor, size)
