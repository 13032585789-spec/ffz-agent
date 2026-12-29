"""Offline tests: the real sheet's contents (as .xlsx), a fake model and a fake web."""
import json
import os

import openpyxl
import pytest

from ffz_agent import config, export, rules
from ffz_agent.llm import FakeLLM
from ffz_agent.pipeline import Run, split_name
from ffz_agent.sheet import MemorySheet
from ffz_agent.web import FakeWeb, Hit

HERE = os.path.dirname(__file__)


def load_sheet() -> MemorySheet:
    wb = openpyxl.load_workbook(os.path.join(HERE, "fixtures", "sheet.xlsx"))
    tabs, links = {}, {}
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows():
            vals = []
            for c in r:
                v = c.value
                if v is None:
                    v = ""
                elif isinstance(v, float) and v.is_integer():
                    v = str(int(v))
                elif hasattr(v, "isoformat"):
                    v = v.date().isoformat() if hasattr(v, "date") else v.isoformat()
                vals.append(str(v))
                if c.hyperlink is not None and c.hyperlink.target:
                    links.setdefault((ws.title, c.column_letter), {})[c.row] = c.hyperlink.target
            rows.append(vals)
        while rows and not any(rows[-1]):
            rows.pop()
        tabs[ws.title] = rows
    return MemorySheet(tabs, links)


def test_rules_caps():
    assert rules.enforce("No", "C Claim")[0] == "Partly"
    assert rules.enforce("No", "D AI inference")[0] == "?"
    assert rules.enforce("No", "A Official")[0] == "No"
    assert "(claim)" in rules.enforce("Partly", "C Claim", "says 100% green")[1]
    assert rules.china_checks("Q2", "No", "bought green certificates in 2025")[0] == "Partly"
    assert rules.china_checks("Q2", "No", "off-grid solar and storage since 2024")[0] == "No"


def test_config_from_sheet():
    s = load_sheet()
    cfg = config.load(s)
    assert cfg.active and cfg.regions == ["China"]
    assert cfg.langs("China") == ["Chinese", "English"]
    assert cfg.queries_per_run == 8 and cfg.max_new == 8 and cfg.backfill == 5
    assert len(cfg.categories) == 11
    assert "A Official" in cfg.rules_text


def test_split_name():
    assert split_name("Tibet (西藏)") == ("Tibet", "西藏")
    assert split_name("Plain") == ("Plain", "")


def fake_model(system, user):
    if "plan today's web searches" in system:
        return {"queries": [{"q": "零碳岛 微电网 2026", "language": "Chinese", "category": "Islands"},
                            {"q": "zero-carbon village off-grid", "language": "English", "category": "Villages"}],
                "next_ideas": ["Test island follow-up"]}
    if "Pick at most" in system:
        return {"pick": [{"url": "https://ex.org/island", "why": "named island"},
                         {"url": "https://ex.org/tibet", "why": "duplicate"}]}
    if "list each specific place" in system:
        if "Test Island" in user:
            return {"candidates": [{"name_en": "Test Island", "name_local": "测试岛", "place": "Zhoushan, Zhejiang",
                                    "type": "island village", "tentative_category": "Fossil Free Zone?",
                                    "summary": "Off-grid microgrid since 2024", "still_to_ask": "Diesel backup?",
                                    "source_label": "Xinhua 2026",
                                    "answers": [{"q": "Q2", "answer": "No", "fuel": "All", "level": "B Media",
                                                 "excerpt": "Island runs on an off-grid microgrid with storage (2026)"},
                                                {"q": "Q6", "answer": "No", "fuel": "All", "level": "C Claim",
                                                 "excerpt": "Operator says all kitchens are electric"}]}]}
        return {"candidates": [{"name_en": "Tibet", "name_local": "西藏", "answers": []}]}
    if "duplicates" in system:
        return {"duplicates": {}}
    if "check an existing candidate" in system:
        return {"answers": [{"q": "Q1", "answer": "Yes", "fuel": "Coal", "level": "A Official",
                             "excerpt": "Small coal mines still listed in 2025", "source_url": ""}],
                "exclusion": ""}
    return {}


def test_full_run(tmp_path):
    s = load_sheet()
    before = {t: len(s.read(t)) for t in ("Candidates", "Evidence", "Search log")}
    web = FakeWeb(
        hits={"零碳岛 微电网 2026": [Hit("Test Island goes off-grid", "https://ex.org/island", "...", "零碳岛 微电网 2026")],
              "zero-carbon village off-grid": [Hit("Tibet", "https://ex.org/tibet", "...", "zero-carbon village off-grid")]},
        pages={"https://ex.org/island": "Test Island text " * 40, "https://ex.org/tibet": "Tibet text " * 40},
    )
    # every existing source page "exists" for the backfill
    for col in ("O", "P"):
        for url in s.links("Candidates", col).values():
            web.pages[url] = "Source page about the place. " * 30
    run = Run(s, config.load(s), FakeLLM(fake_model), web, today="2026-12-28")
    rep = run.run()

    assert rep.status == "ok", rep.errors
    assert rep.round == 6
    assert rep.new_candidates == ["Test Island (测试岛)"]  # Tibet was a duplicate
    cand = s.read("Candidates")
    assert len(cand) == before["Candidates"] + 1
    new = cand[-1]
    assert new[2] == "Island" and new[3] == "To verify" and new[16] == 6
    assert new[6] == "No"          # Q2 off-grid, media source
    assert new[10] == "Partly"     # Q6 claim capped at Partly
    ev = s.read("Evidence")
    assert len(ev) > before["Evidence"]
    assert any(r[1] == "Category" and "Rule check" in r[12] for r in ev)
    assert len(rep.backfilled) == 5
    assert rep.conflicts  # Q1 Yes against existing answers
    log = s.read("Search log")
    assert len(log) == before["Search log"] + 1 and log[-1][1] == 6

    data = export.build(s)
    assert data["meta"]["candidates"] == len(cand) - 1
    assert all(c["url1"] for c in data["candidates"][:5])
    export.write(data, str(tmp_path), rep)
    assert json.load(open(tmp_path / "runs.json"))[0]["round"] == 6


def test_paused():
    s = load_sheet()
    s.tabs["Config"][1][1] = "No"
    rep = Run(s, config.load(s), FakeLLM(fake_model), FakeWeb({}, {})).run()
    assert rep.status.startswith("paused")
    assert "Search log" not in s.appended


def test_geo(tmp_path):
    from ffz_agent.geo import Geocoder, province_of

    assert province_of("Haidong, Qinghai") == "qinghai"
    assert province_of("Xi'an, Shaanxi") == "shaanxi"
    assert province_of("Taiyuan, Shanxi") == "shanxi"
    asked = []

    def fetch(q, country):
        asked.append((q, country))
        return (28.45, 121.89) if q == "大陈岛" else None

    g = Geocoder(str(tmp_path / "c.json"), fetch=fetch, pause=0)
    a = g.locate("Dachen Island (大陈岛)", "Taizhou, Zhejiang", "China")
    assert a == {"lat": 28.45, "lng": 121.89, "precision": "place"} and asked[0] == ("大陈岛", "cn")
    b = g.locate("Nowhere (无此地)", "Haidong, Qinghai", "China")
    assert b["precision"] == "province" and b["lat"] == 36.617
    n = len(asked)
    g.locate("Dachen Island (大陈岛)", "Taizhou, Zhejiang", "China")
    assert len(asked) == n  # cached
    g.save()
    assert "Dachen Island (大陈岛)|Taizhou, Zhejiang|China" in json.load(open(tmp_path / "c.json"))


def test_manual_coordinates():
    s = load_sheet()
    s.tabs["Candidates"][0] += ["Lat", "Lng"]
    s.tabs["Candidates"][1] += ["40.1", "116.2"]
    c = export.build(s)["candidates"][0]
    assert (c["lat"], c["lng"], c["precision"]) == (40.1, 116.2, "manual")


def test_categories_no_partial():
    a = {k: "No" for k in ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]}
    assert rules.strongest_supported_category(a) == "FFZ – all fossil fuels"
    b = dict(a, Q6="Yes")
    fuels = {k: {"Coal"} for k in a}
    assert rules.strongest_supported_category(b, fuels) == "FFZ – coal"
    c = {"Q1": "No"}
    assert rules.strongest_supported_category(c).startswith("FFZ – no extraction")
