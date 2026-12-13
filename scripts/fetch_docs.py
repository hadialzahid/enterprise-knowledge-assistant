"""Download ~100 public GOV.UK documents for the Enterprise Knowledge Assistant.

Two audiences (used for the Week 8 permission test):
  contractor - pages from the HMRC Employment Status Manual (IR35, agencies, umbrellas)
  finance    - GOV.UK guidance on VAT, Corporation Tax, dividends and company expenses

Output:
  data/raw/<audience>/<slug>.html   the page body (HTML)
  data/raw/<audience>/<slug>.json   the full GOV.UK Content API response
  data/sources.csv                  url, title, audience, file
  data/ATTRIBUTION.md               Open Government Licence v3.0 notice

Run from the repo root:   python scripts/fetch_docs.py
Uses only the Python standard library. Content: Crown copyright, Open Government Licence v3.0.
"""

import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.gov.uk"
CONTENT_API = BASE + "/api/content"
SEARCH_API = BASE + "/api/search.json"
HEADERS = {"User-Agent": "enterprise-knowledge-assistant (learning project)"}

MANUAL_PATH = "/hmrc-internal-manuals/employment-status-manual"
CONTRACTOR_LIMIT = 60

FINANCE_QUERIES = [
    "VAT flat rate scheme",
    "VAT registration",
    "Corporation Tax for limited companies",
    "tax on dividends",
    "expenses and benefits for directors",
    "director's loan account",
    "Making Tax Digital for VAT",
    "running a limited company",
]
FINANCE_PER_QUERY = 5
FINANCE_LIMIT = 40

OUT = Path("data")
RAW = OUT / "raw"
PAUSE_SECONDS = 0.3  # be polite to GOV.UK


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def content(path: str) -> dict:
    time.sleep(PAUSE_SECONDS)
    return get_json(CONTENT_API + path)


def slug(path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")[:120]


def child_paths(page: dict) -> list[str]:
    """Child pages of an HMRC manual or manual section."""
    paths = []
    for group in page.get("details", {}).get("child_section_groups", []):
        for child in group.get("child_sections", []):
            if child.get("base_path"):
                paths.append(child["base_path"])
    return paths


def save(page: dict, path: str, audience: str, rows: list, seen: set) -> bool:
    body = page.get("details", {}).get("body")
    if not body or path in seen:
        return False
    folder = RAW / audience
    folder.mkdir(parents=True, exist_ok=True)
    name = slug(path)
    (folder / f"{name}.html").write_text(body, encoding="utf-8")
    (folder / f"{name}.json").write_text(json.dumps(page, indent=2), encoding="utf-8")
    rows.append({
        "url": BASE + path,
        "title": page.get("title", ""),
        "audience": audience,
        "file": f"raw/{audience}/{name}.html",
    })
    seen.add(path)
    print(f"[{audience}] {len(rows):>3}  {page.get('title', '')[:70]}")
    return True


def fetch_contractor(rows: list, seen: set) -> None:
    """Walk the Employment Status Manual breadth-first until the limit."""
    queue = child_paths(content(MANUAL_PATH))
    count = 0
    while queue and count < CONTRACTOR_LIMIT:
        path = queue.pop(0)
        try:
            page = content(path)
        except Exception as err:  # keep going if one page fails
            print(f"  skipped {path}: {err}")
            continue
        if save(page, path, "contractor", rows, seen):
            count += 1
        queue.extend(child_paths(page))


def fetch_finance(rows: list, seen: set) -> None:
    count = 0
    for query in FINANCE_QUERIES:
        params = urllib.parse.urlencode({"q": query, "count": FINANCE_PER_QUERY})
        time.sleep(PAUSE_SECONDS)
        results = get_json(f"{SEARCH_API}?{params}").get("results", [])
        for result in results:
            path = result.get("link", "")
            if not path.startswith("/") or path in seen:
                continue
            try:
                page = content(path)
            except Exception as err:
                print(f"  skipped {path}: {err}")
                continue
            if save(page, path, "finance", rows, seen):
                count += 1
            if count >= FINANCE_LIMIT:
                return


def main() -> None:
    rows: list[dict] = []
    seen: set[str] = set()
    fetch_contractor(rows, seen)
    fetch_finance(rows, seen)

    OUT.mkdir(exist_ok=True)
    with open(OUT / "sources.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["url", "title", "audience", "file"])
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "ATTRIBUTION.md").write_text(
        "Contains public sector information licensed under the Open Government Licence v3.0.\n"
        "Source: GOV.UK (https://www.gov.uk). Crown copyright.\n",
        encoding="utf-8",
    )
    print(f"\nDone: {len(rows)} documents. List in data/sources.csv")


if __name__ == "__main__":
    main()