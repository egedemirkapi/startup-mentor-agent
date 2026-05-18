from mentor.validation import validate_citations, validate_strategy


def test_strips_hallucinated_citations():
    text = "Acme [C1] is the leader. Beta [C99] is a fake. Demand: [D7] real, [D42] fake."
    valid_c = {"C1"}
    valid_d = {"D7"}
    report = validate_citations(text, valid_c, valid_d)
    assert "[C1]" in report.text
    assert "[D7]" in report.text
    assert "[C99]" not in report.text
    assert "[D42]" not in report.text
    assert set(report.stripped_citations) == {"C99", "D42"}


def test_keeps_text_when_all_valid():
    text = "All real: [C1] [C2] [D1]"
    report = validate_citations(text, {"C1", "C2"}, {"D1"})
    assert report.text == text
    assert report.stripped_citations == []


def test_validate_strategy_processes_all_string_fields():
    strategy = {
        "positioning": "vs Acme [C1] and Fake [C99]",
        "icp_detail": "VP Compliance",
        "key_risks": "Risk [D5] real, [D77] fake",
        "verdict": "GO",
    }
    cleaned, stripped = validate_strategy(strategy, {"C1"}, {"D5"})
    assert "[C1]" in cleaned["positioning"]
    assert "[C99]" not in cleaned["positioning"]
    assert "[D5]" in cleaned["key_risks"]
    assert "[D77]" not in cleaned["key_risks"]
    assert cleaned["verdict"] == "GO"
    assert set(stripped) == {"C99", "D77"}


def test_empty_strategy_passthrough():
    cleaned, stripped = validate_strategy({}, set(), set())
    assert cleaned == {}
    assert stripped == []
