"""Command line.

  python -m ffz_agent run      # daily search + evidence + website data
  python -m ffz_agent export   # website data only (no model calls)

Environment: SHEET_ID, GOOGLE_SERVICE_ACCOUNT_JSON, GITHUB_TOKEN (or LLM_API_KEY),
optional LLM_MODEL, LLM_BASE_URL, MAX_MODEL_CALLS, PAGES_PER_RUN, SITE_DATA_DIR.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import config, export
from .sheet import GoogleSheet


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="ffz_agent")
    p.add_argument("command", choices=["run", "export"])
    p.add_argument("--out", default=os.environ.get("SITE_DATA_DIR", "site/data"))
    a = p.parse_args(argv)

    missing = [k for k in ("SHEET_ID", "GOOGLE_SERVICE_ACCOUNT_JSON") if not os.environ.get(k, "").strip()]
    if missing:
        print("Setup incomplete: " + ", ".join(missing) + " is empty. Add it under Settings > Secrets and "
              "variables > Actions (SHEET_ID as a variable, GOOGLE_SERVICE_ACCOUNT_JSON as a secret). See README.")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write("## Setup incomplete\n\nMissing: " + ", ".join(missing) + ". See README, Set up.\n")
        return 2
    sheet = GoogleSheet(os.environ["SHEET_ID"])
    report = None
    if a.command == "run":
        from .llm import LLM
        from .pipeline import Run
        from .web import Web

        cfg = config.load(sheet)
        llm = LLM(max_calls=int(os.environ.get("MAX_MODEL_CALLS", "40")))
        run = Run(sheet, cfg, llm, Web(), pages_per_run=int(os.environ.get("PAGES_PER_RUN", "10")))
        report = run.run()
        md = report.markdown()
        print(md)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(md + "\n")
    from .geo import Geocoder

    geo = Geocoder(os.path.join(a.out, "geocache.json"), max_lookups=int(os.environ.get("GEOCODE_MAX", "60")))
    export.write(export.build(sheet, geo), a.out, report)
    geo.save()
    print(f"website data written to {a.out}")
    return 0 if report is None or report.status != "partly failed" else 1


if __name__ == "__main__":
    sys.exit(main())
