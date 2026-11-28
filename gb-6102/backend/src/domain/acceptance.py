"""有效勘误的翻页。

核收页面只翻有效勘误：撤销、挂起、成环的单不在批次内，但它们的缘由要随页
说明。页与页之间沿用复合键：严格小于上一页最后一条的 ``(签发日, 流水)``，
首屏再加收录水位上界，因此补录的历史件不会挤进正在翻的批次。
"""


def _key(row):
    return (row["issue_date"], row["seq"])


def ordered(rows):
    return sorted(rows, key=_key, reverse=True)


def _less(row, cursor):
    return _key(row) < (cursor["issue_date"], cursor["seq"])


def _cursor(row):
    return {"issue_date": row["issue_date"], "seq": row["seq"]}


def pages(effective, size, water=None):
    """把有效勘误切成全部页，模拟复合游标翻页并记录水位。"""
    if not 1 <= size <= 50:
        raise ValueError("每页条数须为 1–50")
    stream = ordered(effective)
    if water is not None:
        stream = [row for row in stream if row["seq"] <= water]
    output = []
    number = 1
    while stream:
        chunk, rest = stream[:size], stream[size:]
        output.append({"page": number, "rows": chunk,
                       "next": _cursor(chunk[-1]) if rest else None})
        stream = rest
        number += 1
    return output


def page_after(effective, cursor, size, water=None):
    """取严格小于游标的下一页；仅在确实还有后文时给出下一页游标。"""
    if not 1 <= size <= 50:
        raise ValueError("每页条数须为 1–50")
    stream = ordered(effective)
    if water is not None:
        stream = [row for row in stream if row["seq"] <= water]
    if cursor is not None:
        stream = [row for row in stream if _less(row, cursor)]
    chunk, rest = stream[:size], stream[size:]
    return {"rows": chunk, "next": _cursor(chunk[-1]) if rest else None}
