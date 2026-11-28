from datetime import date

from src.domain.adjudication import adjudicate, chain_of, explain, summarise


def rows(*specs):
    return [
        {"seq": seq, "issue_date": date(2026, 11, 23), "chart": "CN-12301",
         "notice": f"notice {seq}", "revokes": revokes}
        for seq, revokes in specs
    ]


def verdicts(*specs):
    return adjudicate(rows(*specs))


def test_plain_notice_is_valid():
    result = verdicts((1, None))
    assert result[1]["status"] == "valid"
    assert result[1]["restored"] is False


def test_revocation_removes_original_from_batch():
    result = verdicts((1, None), (2, 1))
    assert result[1]["status"] == "revoked"
    assert result[2]["status"] == "valid"


def test_original_stays_out_while_one_revocation_remains():
    # 302 and 303 both revoke 301; 304 only cancels 303, so 302 is still effective.
    result = verdicts((301, None), (302, 301), (303, 301), (304, 303))
    assert result[301]["status"] == "revoked"
    assert result[303]["status"] == "revoked"
    assert result[302]["status"] == "valid"
    assert result[304]["status"] == "valid"


def test_original_restored_when_all_revocations_cancelled():
    result = verdicts((301, None), (302, 301), (303, 302))
    assert result[301]["status"] == "valid"
    assert result[301]["restored"] is True
    assert result[302]["status"] == "revoked"


def test_missing_original_suspends_revocation():
    result = verdicts((2, 99))
    assert result[2]["status"] == "suspended"
    assert "#99" in result[2]["reason"]


def test_backfilled_original_resolves_chain():
    before = verdicts((2, 99))
    after = verdicts((2, 99), (99, None))
    assert before[2]["status"] == "suspended"
    assert after[2]["status"] == "valid"
    assert after[99]["status"] == "revoked"


def test_downstream_of_missing_original_suspends():
    result = verdicts((1, 99), (2, 1))
    assert result[1]["status"] == "suspended"
    assert result[2]["status"] == "suspended"


def test_cycle_is_left_for_manual_review():
    result = verdicts((1, 2), (2, 1))
    assert result[1]["status"] == "cycle"
    assert result[2]["status"] == "cycle"


def test_cycle_does_not_hold_unrelated_same_chart_notice():
    result = verdicts((1, 2), (2, 1), (3, None))
    assert result[3]["status"] == "valid"


def test_independent_notice_is_valid_alongside_suspension():
    result = verdicts((1, None), (2, 99), (3, None))
    assert result[1]["status"] == "valid"
    assert result[3]["status"] == "valid"
    assert result[2]["status"] == "suspended"


def test_chain_of_returns_whole_component():
    data = rows((1, None), (2, 1), (3, 2), (4, None))
    assert chain_of(data, {2}) == {1, 2, 3}
    assert chain_of(data, {4}) == {4}


def test_summary_and_explanations():
    result = verdicts((301, None), (302, 301), (303, 302), (308, 350), (309, 310), (310, 309))
    counts = summarise(result)
    assert counts["valid"] == 2  # 301 restored + 303 effective revocation
    assert counts["revoked"] == 1  # 302
    assert counts["suspended"] == 1
    assert counts["cycle"] == 2
    assert counts["restored"] == 1
    lines = explain(result, {"suspended", "cycle", "revoked", "restored"})
    labels = {line["label"] for line in lines}
    assert {"挂起", "待核对", "撤销", "恢复"} == labels
