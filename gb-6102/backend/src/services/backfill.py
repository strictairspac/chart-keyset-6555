"""补录收录批。

同一登记范围内重复补录同号同文只算一次，中断后重试不会重复入库。补录触及
的整条引用链随后重新裁定，接口据此说明恢复、撤销与挂起缘由。
"""

from fastapi import HTTPException

from src.domain import adjudication
from src.domain.edit_records import parse_backfill
from src.services import register_service
from .audit import record


def backfill(db, scope, payload, actor):
    try:
        rows = parse_backfill(payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        outcome = register_service.backup(db, scope, rows)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

    submitted = {row["seq"] for row in outcome["inserted"]} | {row["seq"] for row in outcome["unchanged"]}
    records = [register_service.as_record(row) for row in register_service.load(db, scope)]
    verdicts = adjudication.adjudicate(records)
    # Re-judge the whole chain touched by the submission, even when every record
    # was already present, so a retried backfill still explains the current state.
    chain = adjudication.chain_of(records, submitted)
    if outcome["inserted"]:
        record(db, "backfill", actor, "register", min(row["seq"] for row in outcome["inserted"]))
    return {
        "inserted": sorted(row["seq"] for row in outcome["inserted"]),
        "unchanged": sorted(row["seq"] for row in outcome["unchanged"]),
        "rejudged": sorted(chain),
        "verdicts": {str(seq): verdicts[seq] for seq in sorted(chain) if seq in verdicts},
    }
