"""补录登记与开批快照的集成测试。

需要设置 ``DATABASE_URL`` 指向可写的 MySQL 实例；未设置时整组跳过。
每个用例使用独立的 scope，互不影响。
"""
import os
import uuid

import pytest
from sqlalchemy import create_engine, delete

from src.models.register import register
from src.services import register_service

DATABASE_URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="需要 DATABASE_URL")

ROW = {"seq": 350, "issue_date": "2026-11-18", "chart": "CN-12311", "notice": "补录原件", "revokes": None}


@pytest.fixture
def scope():
    return f"test:{uuid.uuid4().hex}"


@pytest.fixture
def engine():
    engine = create_engine(DATABASE_URL)
    with engine.begin() as db:
        register.metadata.create_all(db)
    yield engine
    engine.dispose()


def _row(seq=350, notice="补录原件"):
    from datetime import date
    return {"seq": seq, "issue_date": date(2026, 11, 18), "chart": "CN-12311",
            "notice": notice, "revokes": None}


def test_backfill_is_idempotent(engine, scope):
    with engine.begin() as db:
        first = register_service.backup(db, scope, [_row()])
    with engine.begin() as db:
        second = register_service.backup(db, scope, [_row()])
    with engine.connect() as db:
        count = len(register_service.load(db, scope))
    assert first["inserted"] and not first["unchanged"]
    assert not second["inserted"] and second["unchanged"]
    assert count == 1


def test_backfill_rejects_same_seq_different_content(engine, scope):
    with engine.begin() as db:
        register_service.backup(db, scope, [_row()])
    with pytest.raises(ValueError):
        with engine.begin() as db:
            register_service.backup(db, scope, [_row(notice="不同内容")])


def test_batch_sees_whole_chain_before_or_after_backfill(engine, scope):
    """开批连接先读后，补录再提交；该连接仍看到重判前的整条链。"""
    with engine.begin() as db:
        register_service.backup(db, scope, [_row(350)])

    reader = engine.connect()
    trans = reader.begin()
    before = [register_service.as_record(r) for r in register_service.load(reader, scope)]

    with engine.begin() as writer:
        register_service.backup(writer, scope, [_row(351, "新增件")])

    during = [register_service.as_record(r) for r in register_service.load(reader, scope)]
    trans.rollback()
    reader.close()

    with engine.connect() as db:
        after = [register_service.as_record(r) for r in register_service.load(db, scope)]

    assert {row["seq"] for row in before} == {row["seq"] for row in during} == {350}
    assert {row["seq"] for row in after} == {350, 351}

    with engine.begin() as db:
        db.execute(delete(register).where(register.c.scope == scope))
