from datetime import date

from src.domain.acceptance import page_after, pages


def notices(*specs):
    return [{"seq": seq, "issue_date": issue, "chart": "CN-1", "notice": "n", "revokes": None}
            for seq, issue in specs]


ITEMS = notices(
    (105, date(2026, 11, 23)), (104, date(2026, 11, 23)), (103, date(2026, 11, 22)),
    (102, date(2026, 11, 20)), (101, date(2026, 11, 19)),
)


def test_pages_follow_composite_descending_order():
    result = pages(ITEMS, 2)
    assert [[row["seq"] for row in page["rows"]] for page in result] == [[105, 104], [103, 102], [101]]
    assert result[0]["next"] == {"issue_date": date(2026, 11, 23), "seq": 104}
    assert result[-1]["next"] is None


def test_pages_never_repeat_or_miss_rows():
    for size in (1, 2, 3, 5, 9):
        flat = [row["seq"] for page in pages(ITEMS, size) for row in page["rows"]]
        assert flat == [105, 104, 103, 102, 101]


def test_watermark_excludes_later_arrivals():
    extra = ITEMS + notices((106, date(2026, 11, 24)))
    flat = [row["seq"] for page in pages(extra, 2, water=105) for row in page["rows"]]
    assert flat == [105, 104, 103, 102, 101]


def test_page_after_only_reports_next_when_more_remain():
    first = page_after(ITEMS, None, 2)
    assert [row["seq"] for row in first["rows"]] == [105, 104]
    assert first["next"] == {"issue_date": date(2026, 11, 23), "seq": 104}
    tail = page_after(ITEMS, {"issue_date": date(2026, 11, 22), "seq": 103}, 2)
    assert [row["seq"] for row in tail["rows"]] == [102, 101]
    assert tail["next"] is None


def test_page_after_exact_fill_has_no_false_next():
    # Two rows follow the cursor, so the page is exactly full but there is no
    # further row: the next cursor must still be None.
    result = page_after(ITEMS, {"issue_date": date(2026, 11, 22), "seq": 103}, 2)
    assert [row["seq"] for row in result["rows"]] == [102, 101]
    assert result["next"] is None
