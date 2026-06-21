"""Smoke tests for the checker. No network, no MCP package required:

    python test_rulecheck.py
"""

import rulecheck


def test_clean_report_passes():
    text = "# Summary\nok\n# Findings\nok\n# Recommendation\nship it"
    result = rulecheck.check_document(text, "final-report")
    assert result["passed"] is True, result
    assert result["findings"] == [], result


def test_missing_section_blocks():
    text = "# Summary\nonly this"
    result = rulecheck.check_document(text, "final-report")
    assert result["passed"] is False
    ids = {f["rule_id"] for f in result["findings"]}
    assert "missing-section" in ids, result


def test_placeholder_blocks():
    text = "# Summary\nTODO\n# Findings\nx\n# Recommendation\ny"
    result = rulecheck.check_document(text, "final-report")
    assert result["passed"] is False
    assert any(f["rule_id"] == "unfilled-placeholder" for f in result["findings"])


def test_long_sentence_warns_but_passes():
    text = "word " * 50
    result = rulecheck.check_document(text, "plain-language")
    assert result["passed"] is True  # warn, not blocker
    assert any(f["rule_id"] == "long-sentence" for f in result["findings"])


def test_unknown_ruleset():
    assert "error" in rulecheck.check_document("x", "nope")


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
            passed += 1
    print(f"\n{passed} passed")
