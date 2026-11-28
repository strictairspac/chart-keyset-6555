"""勘误登记的持久收录。

登记表是补录与开批共享的唯一事实来源：补录写入新件，开批读取整条链后裁定。
收录按 ``(scope, seq)`` 幂等，同号同文的补录不会重复入库；同号不同文则整批
拒绝，避免静默覆盖。写入用方言 upsert 保留先到的行，能与并发的补录共存。开批的
``load`` 在单个事务内一次性读出整份登记表，因此批次要么看见补录提交前的
整条链，要么看见提交后的结果，不会落在中间态。
"""

from time import time

from sqlalchemy import insert, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.models.register import register
from src.utils.serial import content_digest


def _iso(row):
    issue = row["issue_date"]
    return issue.isoformat() if hasattr(issue, "isoformat") else issue


def canonical(row):
    return {
        "seq": row["seq"], "issue_date": _iso(row), "chart": row["chart"],
        "notice": row["notice"], "revokes": row.get("revokes"),
    }


def fingerprint(row):
    return content_digest(canonical(row))


def as_record(row):
    return canonical(row)


def backup(db, scope, rows):
    """幂等补录。返回 ``{"inserted": [...], "unchanged": [...]}``。

    同号同文视为已收录；同号不同文整批拒绝；并发写入保留先到的行并复核。
    """
    attempts = 0
    while attempts < 4:
        attempts += 1
        existing = {
            entry["seq"]: entry for entry in db.execute(
                select(register).where(register.c.scope == scope)
            ).mappings()
        }
        inserted, unchanged, conflicts = [], [], []
        for row in rows:
            digest = fingerprint(row)
            seen = existing.get(row["seq"])
            if seen is None:
                inserted.append((row, digest))
            elif seen["content_hash"] != digest:
                conflicts.append(canonical(row))
            else:
                unchanged.append(canonical(row))
        if conflicts:
            joined = "、".join(f"#{row['seq']}" for row in conflicts)
            raise ValueError(f"流水 {joined} 已收录且内容不同，不能覆盖")
        if not inserted:
            return {"inserted": [], "unchanged": unchanged}
        moment = int(time())
        values = [
            {"scope": scope, **canonical(row), "issue_date": row["issue_date"],
             "content_hash": digest, "recorded_at": moment}
            for row, digest in inserted
        ]
        _upsert_keep(db, values)
        # Reread to learn whether a concurrent backfill won the race with the same
        # content (then this attempt inserted nothing) or a different one (conflict).
        after = {
            entry["seq"]: entry for entry in db.execute(
                select(register).where(register.c.scope == scope)
            ).mappings()
        }
        lost = [row for row, digest in inserted
                if after.get(row["seq"], {}).get("content_hash") != digest]
        if lost:
            joined = "、".join(f"#{row['seq']}" for row in lost)
            raise ValueError(f"流水 {joined} 已收录且内容不同，不能覆盖")
        return {"inserted": [canonical(row) for row, _ in inserted], "unchanged": unchanged}
    raise ValueError("补录与并发写入反复冲突，请稍后重试")


def _upsert_keep(db, values):
    """写新件；并发重复时保留先到的那一行，不改内容。"""
    name = db.dialect.name
    if name == "postgresql":
        statement = pg_insert(register).values(values).on_conflict_do_nothing(
            index_elements=[register.c.scope, register.c.seq])
    else:
        statement = mysql_insert(register).values(values).on_duplicate_key_update(
            content_hash=register.c.content_hash)
    db.execute(statement)


def load(db, scope):
    return list(db.execute(
        select(register).where(register.c.scope == scope).order_by(register.c.seq)
    ).mappings())


def seek(db, scope, cursor, limit, water=None):
    """严格小于最后一条复合键的下一页；可再叠加首屏流水号上界。"""
    statement = select(register).where(register.c.scope == scope)
    if water is not None:
        statement = statement.where(register.c.seq <= water)
    if cursor is not None:
        day, seq = cursor["issue_date"], cursor["seq"]
        statement = statement.where(
            (register.c.issue_date < day) | ((register.c.issue_date == day) & (register.c.seq < seq))
        )
    return list(db.execute(
        statement.order_by(register.c.issue_date.desc(), register.c.seq.desc()).limit(limit)
    ).mappings())


def _scan(db, scope, start, size, water, effective):
    """从游标之后取至多 ``size`` 条有效记录；不足则继续向后续取。"""
    chunk = []
    cursor = start
    while len(chunk) < size:
        batch = seek(db, scope, cursor, size, water)
        if not batch:
            break
        cursor = batch[-1]
        chunk.extend(row for row in batch if row["seq"] in effective)
    return chunk[:size]


def _has_more(db, scope, start, size, water, effective):
    cursor = start
    while True:
        batch = seek(db, scope, cursor, size, water)
        if not batch:
            return False
        if any(row["seq"] in effective for row in batch):
            return True
        cursor = batch[-1]


def page(db, scope, size, water, effective):
    """只翻有效勘误：真实复合索引、seek SQL 与首屏水位上界。"""
    if not 1 <= size <= 50:
        raise ValueError("每页条数须为 1–50")
    output = []
    cursor = None
    number = 1
    while True:
        chunk = _scan(db, scope, cursor, size, water, effective)
        if not chunk:
            break
        tail = chunk[-1]
        more = _has_more(db, scope, tail, size, water, effective)
        output.append({
            "page": number,
            "rows": chunk,
            "next": {"issue_date": _iso(tail), "seq": tail["seq"]} if more else None,
        })
        if not more:
            break
        cursor = {"issue_date": tail["issue_date"], "seq": tail["seq"]}
        number += 1
    return output
