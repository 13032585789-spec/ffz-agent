"""Settings read from the Config tab, and rules text read from the Rules tab."""
from __future__ import annotations

from dataclasses import dataclass, field

from .schema import TAB_CONFIG, TAB_RULES


@dataclass
class Category:
    name: str
    local_examples: str
    english_examples: str


@dataclass
class Config:
    active: bool = True
    regions: list[str] = field(default_factory=lambda: ["China"])
    languages: dict[str, list[str]] = field(default_factory=dict)
    queries_per_run: int = 8
    max_new: int = 8
    backfill: int = 5
    prefer_from: int = 2024
    categories: list[Category] = field(default_factory=list)
    rules_text: str = ""

    def langs(self, region: str) -> list[str]:
        return self.languages.get(region) or ["English"]


def _int(v: str, default: int) -> int:
    try:
        return int(float(str(v).strip()))
    except ValueError:
        return default


def parse_config(rows: list[list[str]], rules_rows: list[list[str]] | None = None) -> Config:
    cfg = Config()
    in_categories = False
    for r in rows:
        r = (r + ["", "", "", ""])[:4]
        key, val = r[0].strip(), r[1].strip()
        if not key:
            in_categories = False
            continue
        low = key.lower()
        if low == "search category":
            in_categories = True
            continue
        if in_categories:
            if (r[3].strip() or "Yes").lower() == "yes":
                cfg.categories.append(Category(key, val, r[2].strip()))
            continue
        if low == "active":
            cfg.active = val.lower() == "yes"
        elif low == "regions":
            cfg.regions = [x.strip() for x in val.split(",") if x.strip()] or cfg.regions
        elif low.startswith("languages:"):
            region = key.split(":", 1)[1].strip()
            cfg.languages[region] = [x.strip() for x in val.split(",") if x.strip()]
        elif low == "queries per run":
            cfg.queries_per_run = _int(val, cfg.queries_per_run)
        elif low == "max new candidates per run":
            cfg.max_new = _int(val, cfg.max_new)
        elif low == "evidence backfill per run":
            cfg.backfill = _int(val, cfg.backfill)
        elif low == "prefer sources from":
            cfg.prefer_from = _int(val, cfg.prefer_from)
    if rules_rows:
        lines = [" | ".join(c for c in r if c.strip()) for r in rules_rows]
        cfg.rules_text = "\n".join(x for x in lines if x)
    return cfg


def load(sheet) -> Config:
    rules = []
    try:
        rules = sheet.read(TAB_RULES)
    except Exception:  # a sheet without a Rules tab still runs, with code rules only
        pass
    return parse_config(sheet.read(TAB_CONFIG), rules)
