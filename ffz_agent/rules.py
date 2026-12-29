"""Judging rules applied in code, so that no model output can break them.

The Rules tab of the sheet explains the same rules to people. The model is told
the rules too, but this module has the last word.
"""
from __future__ import annotations

from .schema import ANSWERS, FUELS, LEVELS, QKEYS

# Strongest answer each evidence level may support.
LEVEL_CAP = {
    "A Official": {"No", "Partly", "Yes", "?"},
    "B Media": {"No", "Partly", "Yes", "?"},
    "C Claim": {"Partly", "Yes", "?"},
    "D AI inference": {"?"},
}


def norm_answer(a: str | None) -> str:
    a = (a or "").strip()
    for x in ANSWERS:
        if a.lower() == x.lower():
            return x
    return "?"


def norm_level(lv: str | None) -> str:
    lv = (lv or "").strip()
    for x in LEVELS:
        if lv.lower() == x.lower() or (lv[:1].upper() == x[:1] and len(lv) <= 2):
            return x
    return "D AI inference"


def norm_fuel(f: str | None) -> str:
    f = (f or "").strip()
    for x in FUELS:
        if f.lower() == x.lower():
            return x
    return "All"


def enforce(answer: str, level: str, excerpt: str = "") -> tuple[str, str, list[str]]:
    """Return (answer, excerpt, notes) after applying the evidence-level caps."""
    answer, level = norm_answer(answer), norm_level(level)
    notes: list[str] = []
    if answer not in LEVEL_CAP[level]:
        if level == "C Claim" and answer == "No":
            notes.append("Rule: a claim supports Partly at most (was No).")
            answer = "Partly"
        else:
            notes.append(f"Rule: {level} supports '?' only (was {answer}).")
            answer = "?"
    if level == "C Claim" and "(claim)" not in excerpt:
        excerpt = (excerpt + " (claim)").strip()
    return answer, excerpt, notes


def china_checks(qkey: str, answer: str, excerpt: str) -> tuple[str, list[str]]:
    """China-specific checks that can be tested from the excerpt text alone."""
    notes: list[str] = []
    text = excerpt.lower()
    if qkey == "Q2" and answer == "No":
        offgrid = any(k in text for k in [
            "off-grid", "off grid", "离网", "microgrid", "微电网", "direct green", "绿电直连",
            "100% local", "self-sufficient", "自给"])
        certificates = any(k in text for k in ["certificate", "绿证", "green power trading", "绿电交易"])
        if certificates and not offgrid:
            notes.append("China check: green certificates or trading do not make Q2 No.")
            answer = "Partly"
        elif not offgrid:
            notes.append("China check: grid power is mostly coal; Q2 No needs off-grid, direct green power or 100% local supply.")
            answer = "Partly"
    return answer, notes


def strongest_supported_category(answers: dict[str, str], fuels_no: dict[str, set] | None = None) -> str:
    """What the answers alone support. There are no 'partial' labels: being free of
    any one fuel for all seven questions, or of extraction, is an FFZ, and the label
    says what the zone is free of.

    `fuels_no` maps a question to the fuels for which the evidence says No
    ({"Q2": {"Coal"}, ...}; "All" means every fuel)."""
    vals = [answers.get(k, "?") for k in QKEYS]
    if all(v == "No" for v in vals):
        return "FFZ \u2013 all fossil fuels"
    if fuels_no:
        free = []
        for fuel in ("Coal", "Oil", "Gas"):
            if all(fuel in fuels_no.get(k, set()) or "All" in fuels_no.get(k, set()) for k in QKEYS):
                free.append(fuel.lower())
        if free:
            return "FFZ \u2013 " + ", ".join(free)
    if answers.get("Q1") == "No":
        return "FFZ \u2013 no extraction (of the fuels the source covers)"
    return "Not yet supported by evidence"


def category_note(tentative: str, answers: dict[str, str], fuels_no: dict[str, set] | None = None) -> str:
    supported = strongest_supported_category(answers, fuels_no)
    n_no = sum(1 for k in QKEYS if answers.get(k) == "No")
    n_unknown = sum(1 for k in QKEYS if answers.get(k, "?") == "?")
    return (f"Rule check: {n_no}/7 answers No, {n_unknown} unknown; "
            f"answers alone support: {supported}. Tentative: {tentative or 'none'}.")
