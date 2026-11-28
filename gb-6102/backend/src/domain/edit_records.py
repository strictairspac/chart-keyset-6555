from datetime import date

FIELDS = {"seq", "issue_date", "chart", "notice", "revokes"}


def _records(payload, field, allow_empty):
    records = payload.get(field)
    if not isinstance(records, list) or len(records) > 300 or (not records and not allow_empty):
        raise ValueError(f"{field} 须为符合行数限制的列表（最多 300 行）")
    parsed = []
    for row in records:
        if not isinstance(row, dict) or not {"seq", "issue_date", "chart", "notice"} <= set(row) or set(row) - FIELDS:
            raise ValueError(f"{field} 须含 seq、issue_date、chart、notice，可选 revokes")
        seq = row["seq"]
        if type(seq) is not int or not 1 <= seq <= 2147483647:
            raise ValueError("收录流水号须为正整数，最大 2147483647")
        issue_date = row["issue_date"]
        try:
            issue = date.fromisoformat(issue_date)
        except (ValueError, TypeError) as exc:
            raise ValueError("签发日须用 YYYY-MM-DD") from exc
        if issue.year < 1970 or issue.isoformat() != issue_date:
            raise ValueError("签发日须用 1970 年以后的 YYYY-MM-DD 日期")
        for key, limit in (("chart", 24), ("notice", 140)):
            if not isinstance(row[key], str) or not row[key].strip() or len(row[key]) > limit:
                raise ValueError(f"{key} 须为不超过 {limit} 字符的内容")
        revokes = row.get("revokes")
        if revokes is not None and (type(revokes) is not int or not 1 <= revokes <= 2147483647):
            raise ValueError("撤销引用须为正整数流水号，或留空")
        parsed.append({**row, "issue_date": issue, "revokes": revokes})
    return parsed


def parse(payload):
    if not isinstance(payload, dict) or set(payload) - {"initial", "arrivals"}:
        raise ValueError("资料须包含 initial、arrivals")
    if not isinstance(payload.get("initial"), list) or not payload.get("initial"):
        raise ValueError("initial 须为非空列表")
    initial = _records(payload, "initial", False)
    arrivals = _records(payload, "arrivals", True)
    ids = [row["seq"] for row in initial + arrivals]
    if len(ids) != len(set(ids)):
        raise ValueError("收录流水号不能重复")
    water = max(row["seq"] for row in initial)
    if any(row["seq"] <= water for row in arrivals):
        raise ValueError("新签发记录的收录流水号必须超过首屏水位")
    return initial, arrivals, water


def validate(payload):
    parse(payload)


def parse_backfill(payload):
    if not isinstance(payload, dict) or set(payload) != {"records"}:
        raise ValueError("补录资料须为包含 records 的对象")
    return _records(payload, "records", False)
