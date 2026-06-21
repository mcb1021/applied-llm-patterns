"""The deterministic checker — pure, transport-independent, no MCP import.

server.py wraps these in MCP tools; test_rulecheck.py exercises them directly.
Keeping the checker free of any transport dependency is the whole point of the
pattern: the same rules run behind stdio MCP, an HTTP server, or a unit test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict


@dataclass
class Finding:
    line: int
    rule_id: str
    severity: str  # "blocker" | "warn" | "note"
    message: str


# --- Rules: pure (lines) -> list[Finding] -------------------------------------

def required_sections(required: list[str]):
    """Factory: flag a document missing any required top-level heading."""
    def rule(lines: list[str]) -> list[Finding]:
        headings = {
            ln.lstrip("# ").strip().lower()
            for ln in lines
            if ln.lstrip().startswith("#")
        }
        return [
            Finding(0, "missing-section", "blocker",
                    f"required section '{name}' is absent")
            for name in required
            if name.lower() not in headings
        ]
    return rule


def long_sentences(max_words: int = 40):
    def rule(lines: list[str]) -> list[Finding]:
        out: list[Finding] = []
        for i, ln in enumerate(lines, start=1):
            for sentence in re.split(r"(?<=[.!?])\s+", ln):
                n = len(sentence.split())
                if n > max_words:
                    out.append(Finding(i, "long-sentence", "warn",
                                       f"sentence runs {n} words (limit {max_words})"))
        return out
    return rule


def unfilled_placeholders(lines: list[str]) -> list[Finding]:
    """Flag TODO / TBD / [bracketed] blanks left in a document meant to be final."""
    pat = re.compile(r"\bTODO\b|\bTBD\b|\[[^\]]+\]")
    return [
        Finding(i, "unfilled-placeholder", "blocker",
                "placeholder left in a document marked final")
        for i, ln in enumerate(lines, start=1)
        if pat.search(ln)
    ]


# --- Rulesets: the registry IS the API surface --------------------------------

RULESETS: dict[str, dict] = {
    "final-report": {
        "description": "A report meant to be submitted: required sections present, "
                       "no placeholders left behind.",
        "rules": [
            required_sections(["Summary", "Findings", "Recommendation"]),
            unfilled_placeholders,
        ],
    },
    "plain-language": {
        "description": "Readability pass: no runaway sentences.",
        "rules": [long_sentences(max_words=40)],
    },
}


def list_rulesets() -> list[str]:
    return sorted(RULESETS)


def describe_ruleset(ruleset: str) -> str:
    if ruleset not in RULESETS:
        return f"unknown ruleset '{ruleset}'. available: {', '.join(sorted(RULESETS))}"
    return RULESETS[ruleset]["description"]


def check_document(text: str, ruleset: str = "final-report") -> dict:
    if ruleset not in RULESETS:
        return {"error": f"unknown ruleset '{ruleset}'", "available": sorted(RULESETS)}
    lines = text.splitlines()
    findings: list[Finding] = []
    for rule in RULESETS[ruleset]["rules"]:
        findings.extend(rule(lines))
    findings.sort(key=lambda f: (f.line, f.rule_id))
    return {
        "ruleset": ruleset,
        "passed": not any(f.severity == "blocker" for f in findings),
        "findings": [asdict(f) for f in findings],
    }
