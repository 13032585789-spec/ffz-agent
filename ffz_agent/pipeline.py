"""One daily run: plan searches, find candidates, record evidence, backfill, log."""
from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field

from . import prompts, rules
from .config import Config
from .schema import (EVIDENCE_QUESTION_LABEL, QKEYS, TAB_CANDIDATES, TAB_EVIDENCE, TAB_LOG,
                     TYPE_NORMALISE)
from .sheet import link_formula


def fill(t: str, **kw) -> str:
    for k, v in kw.items():
        t = t.replace("{" + k + "}", str(v))
    return t


def split_name(cell: str) -> tuple[str, str]:
    m = re.match(r"^(.*?)\s*[（(]([^()（）]*)[)）]\s*$", cell or "")
    return (m.group(1).strip(), m.group(2).strip()) if m else ((cell or "").strip(), "")


def name_key(s: str) -> str:
    return re.sub(r"[\s\-_'’.,()（）]", "", (s or "").lower())


def norm_type(t: str) -> str:
    t = (t or "").strip()
    return TYPE_NORMALISE.get(t.lower(), t[:1].upper() + t[1:] if t else "Other")


@dataclass
class RunReport:
    date: str
    round: int
    sheet: str = "Google Sheets"
    status: str = "ok"
    queries: list[str] = field(default_factory=list)
    new_candidates: list[str] = field(default_factory=list)
    evidence_rows: int = 0
    backfilled: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    model_calls: int = 0
    errors: list[str] = field(default_factory=list)

    def markdown(self) -> str:
        lines = [f"## FFZ run {self.date} (round {self.round}): {self.status}",
                 f"- New candidates: {len(self.new_candidates)}" + (f" ({', '.join(self.new_candidates)})" if self.new_candidates else ""),
                 f"- Evidence rows added: {self.evidence_rows}",
                 f"- Backfilled: {', '.join(self.backfilled) or 'none'}",
                 f"- Queries: {len(self.queries)}; model calls: {self.model_calls}"]
        if self.conflicts:
            lines.append("- Conflicts to review: " + "; ".join(self.conflicts))
        if self.exclusions:
            lines.append("- Suggested exclusions: " + "; ".join(self.exclusions))
        if self.errors:
            lines.append("- Problems: " + "; ".join(self.errors))
        return "\n".join(lines)


class Run:
    def __init__(self, sheet, cfg: Config, llm, web, today: str | None = None,
                 pages_per_run: int = 10, log=print):
        self.sheet, self.cfg, self.llm, self.web = sheet, cfg, llm, web
        self.today = today or dt.date.today().isoformat()
        self.pages_per_run = pages_per_run
        self.log = log
        self.cand = sheet.read(TAB_CANDIDATES)
        self.evid = sheet.read(TAB_EVIDENCE)
        self.logrows = sheet.read(TAB_LOG)
        rounds = [int(float(r[16])) for r in self.cand[1:] if len(r) > 16 and re.match(r"^\d+(\.0)?$", str(r[16]).strip())]
        self.round = (max(rounds) if rounds else 0) + 1
        self.report = RunReport(self.today, self.round)
        self.existing = [r[0] for r in self.cand[1:] if r and r[0].strip()]
        self.keys = set()
        for n in self.existing:
            en, loc = split_name(n)
            self.keys.add(name_key(en))
            if loc:
                self.keys.add(name_key(loc))

    # ---------- helpers ----------
    def used_queries(self) -> list[str]:
        out = []
        for r in self.logrows[1:]:
            if len(r) > 2:
                out += [q.strip() for q in r[2].split(";") if q.strip()]
        return out

    def last_ideas(self) -> str:
        return self.logrows[-1][4] if len(self.logrows) > 1 and len(self.logrows[-1]) > 4 else ""

    def evidence_row(self, name, qkey, a, level, excerpt, url, label, query, note) -> list:
        return [name, EVIDENCE_QUESTION_LABEL.get(qkey, qkey), a["fuel"], a["answer"], level,
                excerpt, link_formula(url, label) if url else "", "AI agent", self.today,
                self.round, query, "No", note]

    def judge(self, raw: dict, region: str) -> dict:
        """Apply the code rules to one answer from the model."""
        q = str(raw.get("q", "")).upper()[:2]
        if q not in QKEYS:
            return {}
        level = rules.norm_level(raw.get("level"))
        excerpt = str(raw.get("excerpt", "")).strip()
        answer, excerpt, notes = rules.enforce(raw.get("answer"), level, excerpt)
        if region.lower() == "china":
            answer, n2 = rules.china_checks(q, answer, excerpt)
            notes += n2
        return {"q": q, "answer": answer, "fuel": rules.norm_fuel(raw.get("fuel")),
                "level": level, "excerpt": excerpt, "notes": notes,
                "source_url": raw.get("source_url", "")}

    # ---------- steps ----------
    def plan(self) -> tuple[list[dict], list[str]]:
        cats = "\n".join(f"- {c.name}: {c.local_examples} | {c.english_examples}" for c in self.cfg.categories)
        langs = {r: self.cfg.langs(r) for r in self.cfg.regions}
        used = self.used_queries()[-150:]
        res = self.llm.json(
            fill(prompts.PLAN, n=self.cfg.queries_per_run),
            json.dumps({"regions_and_languages": langs, "categories": cats,
                        "next ideas from last run": self.last_ideas(),
                        "already used": used}, ensure_ascii=False))
        qs = [q for q in res.get("queries", []) if isinstance(q, dict) and q.get("q")]
        used_keys = {name_key(u) for u in used}
        qs = [q for q in qs if name_key(q["q"]) not in used_keys][: self.cfg.queries_per_run]
        return qs, [str(x) for x in res.get("next_ideas", [])][:8]

    def find(self, queries: list[dict]):
        hits = []
        for q in queries:
            got = self.web.search(q["q"], q.get("language", "English"))
            self.log(f"  {q['q']!r}: {len(got)} results")
            hits += got
        seen, uniq = set(), []
        for h in hits:
            if h.url not in seen:
                seen.add(h.url)
                uniq.append(h)
        if not uniq:
            return []
        listing = "\n".join(f"{i}. {h.title} | {h.url} | {h.snippet[:200]}" for i, h in enumerate(uniq[:80]))
        res = self.llm.json(
            fill(prompts.TRIAGE, k=self.pages_per_run, year=self.cfg.prefer_from),
            f"Already in the sheet: {', '.join(self.existing)[:3000]}\n\nResults:\n{listing}")
        by_url = {h.url: h for h in uniq}
        return [by_url[p["url"]] for p in res.get("pick", []) if isinstance(p, dict) and p.get("url") in by_url][: self.pages_per_run]

    def extract(self, hits, region: str) -> list[dict]:
        found = []
        for h in hits:
            text = self.web.read(h.url)
            if len(text) < 200:
                continue
            res = self.llm.json(
                fill(prompts.EXTRACT, rules=self.cfg.rules_text[:2500], region=region),
                f"Already in the sheet: {', '.join(self.existing)[:2500]}\n\nURL: {h.url}\nTitle: {h.title}\n\nPage text:\n{text}")
            for c in res.get("candidates", []):
                if isinstance(c, dict) and c.get("name_en"):
                    c["_url"], c["_query"], c["_region"] = h.url, h.query, region
                    found.append(c)
        return found

    def dedupe(self, found: list[dict]) -> list[dict]:
        fresh, keys = [], set(self.keys)
        for c in found:
            ks = {name_key(c.get("name_en", "")), name_key(c.get("name_local", ""))} - {""}
            if ks & keys:
                continue
            keys |= ks
            fresh.append(c)
        if fresh and self.existing:
            names = [f"{c['name_en']} ({c.get('name_local', '')})" for c in fresh]
            res = self.llm.json(prompts.DEDUPE, json.dumps({"new": names, "existing": self.existing}, ensure_ascii=False))
            dups = res.get("duplicates", {}) or {}
            fresh = [c for c, n in zip(fresh, names) if n not in dups and c["name_en"] not in dups]
        return fresh[: self.cfg.max_new]

    def add_candidates(self, fresh: list[dict]):
        crow, erow = [], []
        for c in fresh:
            name = c["name_en"].strip() + (f" ({c['name_local'].strip()})" if c.get("name_local") else "")
            judged = [j for j in (self.judge(a, c["_region"]) for a in c.get("answers", [])) if j]
            answers = {k: "?" for k in QKEYS}
            fuels_no: dict[str, set] = {}
            for j in judged:
                if j["answer"] == "No":
                    fuels_no.setdefault(j["q"], set()).add(j["fuel"])
            for j in judged:  # keep the most fossil-heavy answer per question
                order = ["?", "No", "Partly", "Yes"]
                if order.index(j["answer"]) > order.index(answers[j["q"]]):
                    answers[j["q"]] = j["answer"]
            label = c.get("source_label") or "Source"
            crow.append([name, c.get("place", ""), norm_type(c.get("type", "")), "To verify",
                         c.get("tentative_category", ""), *[answers[k] for k in QKEYS],
                         c.get("still_to_ask", ""), c.get("summary", ""),
                         link_formula(c["_url"], label), "", self.round, c["_region"]])
            for j in judged:
                erow.append(self.evidence_row(name, j["q"], j, j["level"], j["excerpt"], c["_url"], label,
                                              c["_query"], " ".join(j["notes"])))
            erow.append([name, "Category", "All", "?", "D AI inference", c.get("tentative_category", ""),
                         link_formula(c["_url"], label), "AI agent", self.today, self.round, c["_query"], "No",
                         rules.category_note(c.get("tentative_category", ""), answers, fuels_no)])
            self.report.new_candidates.append(name)
        self.sheet.append(TAB_CANDIDATES, crow)
        self.sheet.append(TAB_EVIDENCE, erow)
        self.report.evidence_rows += len(erow)

    def backfill(self):
        if self.cfg.backfill <= 0:
            return
        counts = {}
        for r in self.evid[1:]:
            if r and r[0]:
                counts[r[0]] = counts.get(r[0], 0) + 1
        links_o = self.sheet.links(TAB_CANDIDATES, "O")
        links_p = self.sheet.links(TAB_CANDIDATES, "P")
        pool = []
        for i, r in enumerate(self.cand[1:], start=2):
            r = (r + [""] * 18)[:18]
            if r[0] and r[3] == "To verify" and (links_o.get(i) or links_p.get(i)):
                rnd = int(float(r[16])) if re.match(r"^\d+(\.0)?$", str(r[16]).strip()) else 99
                pool.append((counts.get(r[0], 0), rnd, i, r))
        pool.sort(key=lambda x: (x[0], x[1]))
        rows = []
        for _, _, i, r in pool[: self.cfg.backfill]:
            urls = [u for u in (links_o.get(i), links_p.get(i)) if u]
            pages = "\n\n".join(f"URL: {u}\n{self.web.read(u, 4500)}" for u in urls)
            if len(pages) < 300:
                continue
            region = r[17] or "China"
            current = {k: r[5 + n] for n, k in enumerate(QKEYS)}
            res = self.llm.json(
                fill(prompts.BACKFILL, rules=self.cfg.rules_text[:2500], name=r[0], place=r[1], type=r[2],
                     current=json.dumps(current)), pages)
            for a in res.get("answers", []):
                j = self.judge(a, region)
                if not j:
                    continue
                url = j["source_url"] if j["source_url"] in urls else urls[0]
                notes = j["notes"]
                old = current.get(j["q"], "?")
                if j["answer"] != "?" and old not in ("", "?") and old != j["answer"]:
                    notes.append(f"Conflicts with Candidates: {old} -> {j['answer']}")
                    self.report.conflicts.append(f"{r[0]} {j['q']}: {old} -> {j['answer']}")
                rows.append(self.evidence_row(r[0], j["q"], j, j["level"], j["excerpt"], url,
                                              "Source", "existing source", " ".join(notes)))
            if res.get("exclusion"):
                rows.append([r[0], "Exclusion", "All", "?", "D AI inference", res.get("exclusion_reason", ""),
                             link_formula(urls[0], "Source"), "AI agent", self.today, self.round,
                             "existing source", "No", res["exclusion"]])
                self.report.exclusions.append(f"{r[0]}: {res['exclusion']}")
            self.report.backfilled.append(r[0])
        self.sheet.append(TAB_EVIDENCE, rows)
        self.report.evidence_rows += len(rows)

    def run(self) -> RunReport:
        from .llm import BudgetExceeded

        if not self.cfg.active:
            self.report.status = "paused (Config: Active is not Yes)"
            return self.report
        next_ideas: list[str] = []
        try:
            queries, next_ideas = self.plan()
            self.report.queries = [q["q"] for q in queries]
            for region in self.cfg.regions:
                rq = [q for q in queries if q.get("language") in self.cfg.langs(region) or len(self.cfg.regions) == 1]
                hits = self.find(rq)
                fresh = self.dedupe(self.extract(hits, region))
                self.add_candidates(fresh)
            self.backfill()
        except BudgetExceeded as e:
            self.report.errors.append(str(e))
        except Exception as e:  # keep what was written and still log the run
            self.report.status = "partly failed"
            self.report.errors.append(f"{type(e).__name__}: {e}")
        self.report.model_calls = self.llm.calls
        self.sheet.append(TAB_LOG, [[self.today, self.round, "; ".join(self.report.queries),
                                     len(self.report.new_candidates), "; ".join(next_ideas)]])
        return self.report
