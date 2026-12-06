"""Make sure every event with no website has had a web search for one, and keep a record of it.

The nightly Claude routine uses this (see ROUTINE.md). Events that come from auto_add.py or by
hand often have no readable site, and nothing else ever looks for one.

  python scripts/check_site.py due                 events to search; exits 1 if there are any
  python scripts/check_site.py try <id> <url>      run the website check only, change nothing
  python scripts/check_site.py add <id> <url> --query "<search>"
                                                   check the page, add it to "watch", record the search
  python scripts/check_site.py none <id> --query "<search>" [<url> ...]
                                                   record a search that found no usable page

A page is accepted by the same rules as the "Suggest a website" form (intake.evaluate_website):
it loads, the nightly check can read it, it is not a social site, and it names the event.

data/site_search.json keeps, per event: "at" (date of the last search), "query", "found" (the page
added, or null) and "tried" (the pages that failed the check).
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import intake  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "data" / "site_search.json"
CATALOG = ROOT / "data" / "catalog.json"
MAX_AGE_DAYS = 30  # search again after this; organizers put sites up late


def load_catalog() -> list[dict]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))["events"]


def load_record() -> dict:
    return json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}


def save_record(rec: dict) -> None:
    RECORD.write_text(json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def due(catalog: list[dict], rec: dict, today: dt.date) -> list[dict]:
    out = []
    for ev in catalog:
        if ev.get("watch"):
            continue
        at = rec.get(ev["id"], {}).get("at")
        if not at or (today - dt.date.fromisoformat(at)).days > MAX_AGE_DAYS:
            out.append(ev)
    return out


def check(eid: str, url: str) -> tuple[dict | None, str]:
    try:
        ev, site = intake.evaluate_website({"event": eid, "website": url}, load_catalog())
        return ev, site
    except intake.Reject as e:
        return None, str(e)


def main(argv: list[str]) -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    cmd = argv[0] if argv else "due"
    rec = load_record()

    if cmd == "due":
        evs = due(load_catalog(), rec, today)
        for ev in evs:
            last = rec.get(ev["id"], {}).get("at", "never")
            print(f'{ev["id"]:26} last searched {last:10}  {ev["name"]}  ({ev["region"]}; IFPA: {", ".join(ev["keys"])})')
        print(f"{len(evs)} event(s) with no website need a search.")
        return 1 if evs else 0

    query = ""
    if "--query" in argv:
        i = argv.index("--query")
        query = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    if cmd in ("add", "none") and not query.strip():
        print("Give the search you ran with --query.")
        return 2

    if cmd in ("try", "add") and len(argv) == 3:
        eid, url = argv[1], argv[2]
        ev, msg = check(eid, url)
        if not ev:
            print(f"REJECTED {url}: {msg}")
            return 2
        print(f"OK {url} passes the check for {ev['short']}.")
        if cmd == "add":
            intake.add_watch(ev["id"], msg)
            rec[ev["id"]] = {"at": today.isoformat(), "query": query, "found": msg}
            save_record(rec)
            print(f"Added to watch. Run: python scripts/fetch_pages.py {ev['id']}")
        return 0

    if cmd == "none" and len(argv) >= 2:
        eid, urls = argv[1], argv[2:]
        ev = next((e for e in load_catalog() if e["id"] == eid), None)
        if not ev:
            print(f"No event with id {eid}.")
            return 2
        for u in urls:  # a page that passes should be added, not written off
            ok, _ = check(eid, u)
            if ok:
                print(f"{u} passes the check. Use: python scripts/check_site.py add {eid} {u}")
                return 2
        rec[eid] = {"at": today.isoformat(), "query": query, "found": None, "tried": urls}
        save_record(rec)
        print(f"Recorded: no usable website for {ev['short']} ({len(urls)} page(s) tried).")
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
