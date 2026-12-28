"""Read and write the candidate sheet (Google Sheets).

`GoogleSheet` talks to Google with a service account. `MemorySheet` keeps the same
tabs in memory, for tests and dry runs.
"""
from __future__ import annotations

import json
import os
import re
from typing import Protocol

HYPERLINK_RE = re.compile(r'^=HYPERLINK\("([^"]+)"\s*[,;]\s*"([^"]*)"\)$', re.I)


def link_formula(url: str, label: str) -> str:
    label = (label or url).replace('"', "'")
    return f'=HYPERLINK("{url}","{label}")'


class Sheet(Protocol):
    def read(self, tab: str) -> list[list[str]]: ...
    def links(self, tab: str, col: str) -> dict[int, str]: ...
    def append(self, tab: str, rows: list[list]) -> None: ...


class GoogleSheet:
    """A Google spreadsheet opened with a service account.

    Needs GOOGLE_SERVICE_ACCOUNT_JSON (the key file's JSON text) and the sheet
    shared with the service account's email as an editor.
    """

    def __init__(self, sheet_id: str, creds_json: str | None = None):
        import gspread  # imported here so tests need no Google libraries

        info = json.loads(creds_json or os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
        self.gc = gspread.service_account_from_dict(info)
        self.sh = self.gc.open_by_key(sheet_id)
        self._ws = {}

    def ws(self, tab: str):
        if tab not in self._ws:
            self._ws[tab] = self.sh.worksheet(tab)
        return self._ws[tab]

    def read(self, tab: str) -> list[list[str]]:
        return self.ws(tab).get_all_values()

    def links(self, tab: str, col: str) -> dict[int, str]:
        """URL behind each cell of a column, by 1-based row number.

        Works for cell links (from an .xlsx import or typed in the UI) and for
        =HYPERLINK() formulas.
        """
        out: dict[int, str] = {}
        rng = f"'{tab}'!{col}1:{col}"
        meta = self.sh.fetch_sheet_metadata(params={
            "ranges": rng, "includeGridData": "true",
            "fields": "sheets.data.rowData.values.hyperlink,sheets.data.rowData.values.userEnteredValue",
        })
        rows = meta["sheets"][0]["data"][0].get("rowData", [])
        for i, r in enumerate(rows, start=1):
            v = (r.get("values") or [{}])[0]
            url = v.get("hyperlink")
            if not url:
                f = (v.get("userEnteredValue") or {}).get("formulaValue", "")
                m = HYPERLINK_RE.match(f)
                url = m.group(1) if m else None
            if url:
                out[i] = url
        return out

    def append(self, tab: str, rows: list[list]) -> None:
        if not rows:
            return
        ws = self.ws(tab)
        first_new = len(ws.get_all_values()) + 1
        ws.append_rows(rows, value_input_option="USER_ENTERED", table_range="A1")
        # Give the new rows the same dropdowns as row 2.
        if first_new > 2:
            n = len(rows)
            self.sh.batch_update({"requests": [{"copyPaste": {
                "source": {"sheetId": ws.id, "startRowIndex": 1, "endRowIndex": 2},
                "destination": {"sheetId": ws.id, "startRowIndex": first_new - 1,
                                "endRowIndex": first_new - 1 + n},
                "pasteType": "PASTE_DATA_VALIDATION"}}]})

    def update_cell(self, tab: str, row: int, col: int, value) -> None:
        self.ws(tab).update_cell(row, col, value)


class MemorySheet:
    """In-memory sheet with the same interface, for tests and --dry-run."""

    def __init__(self, tabs: dict[str, list[list[str]]], links: dict[tuple[str, str], dict[int, str]] | None = None):
        self.tabs = {k: [list(r) for r in v] for k, v in tabs.items()}
        self._links = links or {}
        self.appended: dict[str, list[list]] = {}

    def read(self, tab: str) -> list[list[str]]:
        return [list(r) for r in self.tabs.get(tab, [])]

    def links(self, tab: str, col: str) -> dict[int, str]:
        out = dict(self._links.get((tab, col), {}))
        idx = ord(col) - ord("A")
        for i, r in enumerate(self.tabs.get(tab, []), start=1):
            if len(r) > idx and isinstance(r[idx], str):
                m = HYPERLINK_RE.match(r[idx])
                if m:
                    out[i] = m.group(1)
        return out

    def append(self, tab: str, rows: list[list]) -> None:
        self.tabs.setdefault(tab, []).extend([[("" if c is None else c) for c in r] for r in rows])
        self.appended.setdefault(tab, []).extend(rows)

    def update_cell(self, tab: str, row: int, col: int, value) -> None:
        r = self.tabs[tab][row - 1]
        while len(r) < col:
            r.append("")
        r[col - 1] = value
