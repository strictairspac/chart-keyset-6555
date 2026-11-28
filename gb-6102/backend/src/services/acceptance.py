"""有效勘误核收翻页接口。

页面只翻有效勘误，撤销、挂起、成环的单不出现，但每页返回挂起、撤销与恢复
的缘由。游标来自上一页最后一条，水位沿用开批时的首屏上界。
"""

from fastapi import HTTPException

from src.domain import adjudication
from src.domain.acceptance import page_after
from src.domain.edit_records import parse
from src.services import register_service


def _scope(case_id):
    return f"case:{case_id}"


def _water(payload):
    return parse(payload)[2]


def _records(rows):
    return [register_service.as_record(row) for row in rows]


def acceptance_page(db, case_id, payload, cursor, size):
    if not 1 <= size <= 50:
        raise HTTPException(422, "每页条数须为 1–50")
    water = _water(payload)
    rows = _records(register_service.load(db, _scope(case_id)))
    if not rows:
        raise HTTPException(409, "该资料尚未开批，先提交一次执行")
    verdicts = adjudication.adjudicate(rows)
    effective = [row for row in rows
                 if verdicts[row["seq"]]["status"] == adjudication.VALID and row["seq"] <= water]
    window = page_after(effective, cursor, size, water)
    return {
        "water": water,
        "size": size,
        "rows": [{**row, "status": verdicts[row["seq"]]["status"],
                  "reason": verdicts[row["seq"]]["reason"]} for row in window["rows"]],
        "next": window["next"],
        "explanations": adjudication.explain(
            verdicts, {"suspended", "cycle", "revoked", "restored"}
        ),
    }
