"""勘误核收批次。

开批时在单个数据库事务里读出整条登记链并裁定，再用首屏收录水位框定本轮
范围，只按有效勘误翻页。补录与开批并发时，批次要么看见整条链重判前的
状态，要么看见重判后的状态。
"""

from .acceptance import pages as in_memory_pages
from .adjudication import VALID, adjudicate, explain, summarise
from .audit import compare
from .edit_records import parse
from src.services import register_service

CONFIG = {
    "title": "澄锚海道·海图勘误翻页核收",
    "team": "澄锚海图发行处（9 人）",
    "description": "勘误签发和入库顺序可能不同，换页中到达的新单不能让旧单漏领或领两次。",
    "direction": "查询优化 / 复合游标分页",
    "mechanism": "MySQL 复合索引按签发日和收录流水号寻址，用固定收录水位隔离后入队的勘误；撤销与补录沿引用重判。",
    "modules": ["勘误交班", "签发与收录", "翻页回放", "勘误核收单"],
    "unit": "勘误收录批次",
    "max_parameter": 50,
    "parameter_label": "每页条数",
    "default_parameter": 2,
    "facts": ["OFFSET 重复", "撤销沿引用重判", "水位游标无异常"],
    "palette": 2,
    "fixture": "CN-1124-撤销链",
}


def notice(seq, issue_date, chart, amendment, revokes=None):
    return {"seq": seq, "issue_date": issue_date, "chart": chart, "notice": amendment, "revokes": revokes}


BULLETIN = [
    notice(105, "2026-11-23", "CN-12301", "外堤浮标灯质更正为黄闪"),
    notice(104, "2026-11-23", "CN-12301", "东锚地界线北移"),
    notice(103, "2026-11-23", "CN-12302", "西汊浅点深度更正"),
    notice(102, "2026-11-20", "CN-12310", "航道施工区撤销"),
    notice(101, "2026-11-19", "CN-12310", "南引桥限高复核"),
]

# 撤销链样本：301 被 302、303 两张撤销单指向，304 又撤销 303；312 被 313
# 撤销、313 再被 314 撤销（原件恢复）；308 指向尚未收录的 350（挂起）；
# 309 与 310 引用成环；305、311 与各自的链同海图但未牵涉。
CHAIN = [
    notice(301, "2026-11-23", "CN-12301", "外堤浮标灯质更正为黄闪"),
    notice(302, "2026-11-23", "CN-12301", "撤销 301 的灯质更正", revokes=301),
    notice(303, "2026-11-23", "CN-12301", "再次撤销 301 的灯质更正", revokes=301),
    notice(304, "2026-11-23", "CN-12301", "撤销 303 的第二次撤销", revokes=303),
    notice(305, "2026-11-23", "CN-12301", "东锚地界线北移（未牵涉）"),
    notice(306, "2026-11-22", "CN-12310", "航道施工区撤销"),
    notice(307, "2026-11-22", "CN-12310", "撤销 306 的施工区通告", revokes=306),
    notice(308, "2026-11-21", "CN-12311", "撤销尚未收录的原件 350", revokes=350),
    notice(309, "2026-11-21", "CN-12311", "与 310 互相撤销", revokes=310),
    notice(310, "2026-11-21", "CN-12311", "与 309 互相撤销", revokes=309),
    notice(311, "2026-11-21", "CN-12311", "北港灯塔弧区复核（未牵涉）"),
    notice(312, "2026-11-20", "CN-12302", "西汊浅点深度更正"),
    notice(313, "2026-11-20", "CN-12302", "撤销 312 的浅点更正", revokes=312),
    notice(314, "2026-11-20", "CN-12302", "撤销 313，恢复 312", revokes=313),
]

FIXTURES = [
    {
        "code": "CN-1124-NAV", "title": "CN-1124-航标勘误", "description": "领首屏后收两单，一新一补录。",
        "payload": {
            "initial": BULLETIN,
            "arrivals": [
                notice(106, "2026-11-24", "CN-12311", "新增通航浮标"),
                notice(107, "2026-11-21", "CN-12311", "补录北港灯塔弧区"),
            ],
        },
    },
    {
        "code": "CN-1124-QT", "title": "安静窗口回放", "description": "交接窗口没有后到勘误。",
        "payload": {"initial": BULLETIN[2:], "arrivals": []},
    },
    {
        "code": "CN-1124-REV", "title": "CN-1124-撤销链", "description": "撤销、恢复、挂起、成环与同海图独立件；补录被引原件后沿引用重判。",
        "payload": {
            "initial": CHAIN,
            "arrivals": [
                notice(315, "2026-11-24", "CN-12311", "新签发通航浮标"),
                notice(316, "2026-11-24", "CN-12302", "新签发浅点复核"),
            ],
        },
    },
]


def _verdict_rows(verdicts, batch):
    output = []
    for page in batch:
        for row in page["rows"]:
            verdict = verdicts[row["seq"]]
            output.append({
                "页": page["page"], "流水": row["seq"], "签发": register_service._iso(row), "海图": row["chart"],
                "勘误": row["notice"], "核收标记": "恢复入批" if verdict["restored"] else "有效勘误",
                "状态": verdict["label"], "缘由": verdict["reason"],
            })
    return output


def _serialise_pages(batch, verdicts):
    return [{
        "page": page["page"],
        "rows": [{
            **register_service.as_record(row),
            "状态": verdicts[row["seq"]]["label"], "缘由": verdicts[row["seq"]]["reason"],
        } for row in page["rows"]],
        "next": page["next"],
    } for page in batch]


def _replay(initial, later, water, parameter, db):
    streams = compare(db, initial, later, water, parameter)
    rows, metrics = [], {}
    expected = {row["seq"] for row in initial}
    for strategy, stream in streams:
        seen = set()
        duplicate = mixed = 0
        for page, row in stream:
            seq = row["seq"]
            repeated = seq in seen
            mixed += seq not in expected
            duplicate += repeated
            seen.add(seq)
            mark = "重复" if repeated else "后到混入" if seq not in expected else "首屏批原件"
            rows.append({
                "方式": strategy, "页": page, "流水": seq, "签发": row["issue_date"].isoformat(),
                "海图": row["chart"], "勘误": row["notice"], "核收标记": mark,
            })
        metrics[strategy] = (duplicate, mixed, len(expected - seen))
    return rows, metrics


def run(payload, parameter, db, scope=None):
    if type(parameter) is not int or not 1 <= parameter <= 50:
        raise ValueError("每页条数须为 1–50")
    initial, arrivals, water = parse(payload)

    if scope:
        # The register holds the whole chain: first screen plus later arrivals.
        # Arrivals over the watermark still participate in adjudication (a newly
        # issued revocation can reach back into the first screen), but only
        # records at or below the watermark enter this batch. Backup is
        # idempotent, so a retried batch after an interruption does not duplicate.
        register_service.backup(db, scope, initial + arrivals)
        rows = [register_service.as_record(row) for row in register_service.load(db, scope)]
        verdicts = adjudicate(rows)
        effective = {row["seq"] for row in rows
                     if verdicts[row["seq"]]["status"] == VALID and row["seq"] <= water}
        batch = register_service.page(db, scope, parameter, water, effective)
    else:
        rows = [register_service.as_record(row) for row in initial + arrivals]
        verdicts = adjudicate(rows)
        effective = [row for row in rows
                     if verdicts[row["seq"]]["status"] == VALID and row["seq"] <= water]
        batch = in_memory_pages(effective, parameter, water)

    replay_rows, replay_metrics = _replay(initial, arrivals, water, parameter, db)
    counts = summarise(verdicts)
    metrics = {
        "有效勘误": counts[VALID], "撤销": counts["revoked"], "挂起": counts["suspended"],
        "待核对": counts["cycle"], "恢复": counts["restored"],
        "OFFSET 重复": replay_metrics["实时 OFFSET"][0],
        "实时游标混入": replay_metrics["实时游标"][1],
        "水位游标异常": sum(replay_metrics["水位游标"]),
    }
    summary = (
        f"首屏水位 {water}，登记 {len(rows)} 条，有效 {counts[VALID]} 条中 "
        f"{len(effective)} 条在本轮入批；撤销 {counts['revoked']}、挂起 {counts['suspended']}、"
        f"待核对 {counts['cycle']}、恢复 {counts['restored']}。"
    )
    return {
        "summary": summary,
        "water": water,
        "metrics": metrics,
        "rows": _verdict_rows(verdicts, batch),
        "pages": _serialise_pages(batch, verdicts),
        "explanations": explain(verdicts, {"suspended", "cycle", "revoked", "restored"}),
        "replay": replay_rows,
    }
