from src.config.resources import engine
from src.services import backfill as backfill_service, cases as case_service


def backfill(case_id, data, user):
    with engine.begin() as db:
        case_service.get(db, case_id)
        return backfill_service.backfill(db, f"case:{case_id}", {"records": data.records}, user["username"])
