"""Turn the sheet into the JSON files the website reads (site/data/)."""
from __future__ import annotations

import datetime as dt
import json
import os

from .pipeline import norm_type
from .schema import (JURISDICTION_TYPES, QKEYS, TAB_CANDIDATES, TAB_EVIDENCE, TAB_LOG)
from .sheet import HYPERLINK_RE


def _num(v, default=None):
    try:
        return int(float(str(v).strip()))
    except ValueError:
        return default


def _date(v: str) -> str:
    v = str(v).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return v


def _cell_link(v: str) -> tuple[str, str]:
    m = HYPERLINK_RE.match(str(v))
    return (m.group(2), m.group(1)) if m else (str(v), "")


def locate(full, lat_i, lng_i, r, geocoder) -> dict:
    try:
        if lat_i is not None and lng_i is not None and full[lat_i] and full[lng_i]:
            return {"lat": float(full[lat_i]), "lng": float(full[lng_i]), "precision": "manual"}
    except (ValueError, IndexError):
        pass
    if geocoder is None:
        return {"lat": None, "lng": None, "precision": "unknown"}
    return geocoder.locate(r[0], r[1], r[17] or "China")


def build(sheet, geocoder=None) -> dict:
    cand = sheet.read(TAB_CANDIDATES)
    evid = sheet.read(TAB_EVIDENCE)
    logs = sheet.read(TAB_LOG)
    lo, lp = sheet.links(TAB_CANDIDATES, "O"), sheet.links(TAB_CANDIDATES, "P")
    lg = sheet.links(TAB_EVIDENCE, "G")

    searchlog = []
    for r in logs[1:]:
        r = (r + [""] * 5)[:5]
        if not r[0]:
            continue
        searchlog.append({"date": _date(r[0]), "round": _num(r[1], 0), "queries_text": r[2],
                          "queries": len([q for q in r[2].split(";") if q.strip()]),
                          "new_rows": _num(r[3], 0), "next_ideas": r[4]})
    round_date = {}
    for s in searchlog:
        round_date.setdefault(s["round"], s["date"])

    evidence, ev_count, checked = [], {}, {}
    for i, r in enumerate(evid[1:], start=2):
        r = (r + [""] * 13)[:13]
        if not r[0]:
            continue
        label, url = _cell_link(r[6])
        evidence.append({"candidate": r[0], "question": r[1], "fuel": r[2], "answer": r[3], "level": r[4],
                         "excerpt": r[5], "source": label, "url": lg.get(i) or url, "by": r[7],
                         "date": _date(r[8]), "round": _num(r[9]), "query": r[10],
                         "checked": r[11] == "Yes", "note": r[12]})
        ev_count[r[0]] = ev_count.get(r[0], 0) + 1
        if r[11] == "Yes":
            checked[r[0]] = checked.get(r[0], 0) + 1

    head = [h.strip().lower() for h in (cand[0] if cand else [])]
    lat_i = head.index("lat") if "lat" in head else None
    lng_i = head.index("lng") if "lng" in head else None

    candidates = []
    for i, full in enumerate(cand[1:], start=2):
        r = (full + [""] * 18)[:18]
        if not r[0]:
            continue
        t = norm_type(r[2])
        qs = {k.lower(): (r[5 + n] or "?") for n, k in enumerate(QKEYS)}
        rnd = _num(r[16])
        s1, u1 = _cell_link(r[14])
        s2, u2 = _cell_link(r[15])
        candidates.append({
            "row": i, "candidate": r[0], "place": r[1], "type": t,
            "track": "B: jurisdiction" if t in JURISDICTION_TYPES else "A: small zone",
            "status": r[3] or "To verify", "category": r[4], **qs,
            "answered_no": sum(1 for v in qs.values() if v == "No"),
            "unknown": sum(1 for v in qs.values() if v in ("?", "")),
            "still_to_ask": r[12], "summary": r[13],
            "source1": s1, "url1": lo.get(i) or u1, "source2": s2, "url2": lp.get(i) or u2,
            "round": rnd, "added": round_date.get(rnd, ""), "region": r[17] or "China",
            "evidence_rows": ev_count.get(r[0], 0), "checked_rows": checked.get(r[0], 0),
            **locate(full, lat_i, lng_i, r, geocoder),
        })

    meta = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "candidates": len(candidates), "evidence": len(evidence),
            "with_evidence": sum(1 for c in candidates if c["evidence_rows"]),
            "rounds": len(searchlog)}
    return {"candidates": candidates, "evidence": evidence, "searchlog": searchlog, "meta": meta}


def write(data: dict, outdir: str, report=None) -> None:
    os.makedirs(outdir, exist_ok=True)
    for k in ("candidates", "evidence", "searchlog", "meta"):
        with open(os.path.join(outdir, f"{k}.json"), "w", encoding="utf-8") as f:
            json.dump(data[k], f, ensure_ascii=False, indent=1)
    if report is not None:
        path = os.path.join(outdir, "runs.json")
        runs = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                runs = json.load(f)
        runs.append({k: v for k, v in report.__dict__.items()})
        with open(path, "w", encoding="utf-8") as f:
            json.dump(runs[-60:], f, ensure_ascii=False, indent=1)

