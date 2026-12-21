#!/usr/bin/env python3
"""
Police Accountability News — website page builder
-------------------------------------------------
Searches Google News for U.S. stories on police misconduct and police-related
lawsuits, keeps a rolling archive of the last few days, and writes a styled
web page to docs/index.html. GitHub Pages publishes that page, and the
GoDaddy site shows it on its News page through an embedded frame.

Uses only the Python standard library — nothing to install.

Run locally:   python news_bot.py
Then open docs/index.html in a browser to preview.
"""

import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# SETTINGS — edit these freely.
# Each section becomes a filter tab on the page. Each query is a Google News
# search (quotes = exact phrase, OR = either word).
# ---------------------------------------------------------------------------
SECTIONS = {
    "Misconduct & Use of Force": [
        '"police misconduct"',
        '"excessive force" police',
        '"police brutality"',
        'officer charged OR indicted OR arrested "police officer"',
        '"police shooting" investigation',
    ],
    "Lawsuits & Settlements": [
        'police lawsuit settlement',
        '"civil rights lawsuit" police',
        '"wrongful arrest" OR "false arrest" police lawsuit',
        '"wrongful death" lawsuit police',
        'police department sued',
    ],
}

PAGE_TITLE = "Police Accountability News"
PAGE_SUBTITLE = "Stories from across the United States on police misconduct and accountability"
ARCHIVE_DAYS = 7             # how many days of stories stay on the page
MAX_NEW_PER_SECTION = 20     # cap on new stories added per section per run
TIMEZONE = ZoneInfo("America/New_York")

# Sources that are usually noise for this purpose (press-release mills, etc.).
BLOCKED_SOURCES = {
    "openpr.com", "einpresswire", "prnewswire", "globenewswire", "yahoo finance",
}

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "docs"
DATA_FILE = OUT_DIR / "articles.json"
PAGE_FILE = OUT_DIR / "index.html"

FEED_URL = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
USER_AGENT = "Mozilla/5.0 (compatible; PoliceNewsPage/1.0)"


# ---------------------------------------------------------------------------
# Fetching and parsing
# ---------------------------------------------------------------------------
def fetch_feed(query: str) -> bytes:
    url = FEED_URL.format(q=urllib.parse.quote_plus(f"{query} when:2d"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def parse_feed(xml_bytes: bytes) -> list[dict]:
    """Turn a Google News RSS feed into a list of article dicts."""
    articles = []
    root = ET.fromstring(xml_bytes)
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        source = (item.findtext("source") or "").strip()
        pub = item.findtext("pubDate")
        if not title or not link:
            continue
        # Google appends " - Source Name" to titles; strip it for a cleaner look.
        if source and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")].strip()
        try:
            published = parsedate_to_datetime(pub) if pub else None
        except (TypeError, ValueError):
            published = None
        articles.append({
            "title": title,
            "link": link,
            "source": source or "Unknown source",
            "published": published.astimezone(timezone.utc).isoformat() if published else None,
        })
    return articles


def normalize(title: str) -> str:
    """Key used to spot the same story syndicated under slightly different titles."""
    t = re.sub(r"[^a-z0-9]+", " ", title.lower())
    words = [w for w in t.split() if len(w) > 2]
    return " ".join(words[:10])


def is_blocked(source: str) -> bool:
    s = source.lower().replace(" ", "")
    return any(b.replace(" ", "") in s for b in BLOCKED_SOURCES)


LAWSUIT_WORDS = re.compile(
    r"\b(lawsuits?|sues|sued|suing|settle[sd]?|settlements?|verdicts?|jury|juries|"
    r"awards?|awarded|damages|litigation|claims? filed|federal suit|civil suit)\b", re.I)


def classify(title: str, found_by: str) -> str:
    """Tag by what the headline is about, not just which search found it."""
    if LAWSUIT_WORDS.search(title) and "Lawsuits & Settlements" in SECTIONS:
        return "Lawsuits & Settlements"
    if found_by == "Lawsuits & Settlements" and "Misconduct & Use of Force" in SECTIONS:
        return "Misconduct & Use of Force"
    return found_by


def parse_iso(s):
    return datetime.fromisoformat(s) if s else None


# ---------------------------------------------------------------------------
# Archive (docs/articles.json) — keeps stories across runs
# ---------------------------------------------------------------------------
def load_archive() -> list[dict]:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print("  ! articles.json was unreadable; starting fresh", file=sys.stderr)
    return []


def update_archive(archive: list[dict], fetcher=fetch_feed, now=None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=ARCHIVE_DAYS)

    # Drop anything too old, and remember what we already have.
    kept = [a for a in archive
            if (parse_iso(a.get("published")) or parse_iso(a["added"])) >= cutoff]
    seen = {normalize(a["title"]) for a in kept}
    added_total = 0

    for section, queries in SECTIONS.items():
        new_items = []
        for q in queries:
            try:
                items = parse_feed(fetcher(q))
            except Exception as e:  # one bad query shouldn't sink the page
                print(f"  ! query failed ({q}): {e}", file=sys.stderr)
                continue
            for a in items:
                pub = parse_iso(a["published"])
                if pub and pub < cutoff:
                    continue
                if pub and pub > now + timedelta(hours=1):   # bogus future dates
                    a["published"] = now.isoformat()
                if is_blocked(a["source"]):
                    continue
                key = normalize(a["title"])
                if key in seen:
                    continue
                seen.add(key)
                a["section"] = classify(a["title"], section)
                a["added"] = now.isoformat()
                new_items.append(a)
        new_items.sort(key=lambda a: a["published"] or a["added"], reverse=True)
        new_items = new_items[:MAX_NEW_PER_SECTION]
        kept.extend(new_items)
        added_total += len(new_items)
        print(f"  {section}: {len(new_items)} new")

    kept.sort(key=lambda a: a.get("published") or a["added"], reverse=True)
    print(f"  {added_total} new stories, {len(kept)} on the page")
    return kept


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
CSS = """
*{box-sizing:border-box}
body{margin:0;background:#fff;color:#1b1b1b;font-family:'Old Standard TT',Georgia,serif;
  -webkit-font-smoothing:antialiased}
.wrap{max-width:860px;margin:0 auto;padding:40px 24px 56px}
header{text-align:center;margin-bottom:28px}
h1{font-family:'Karla',Arial,sans-serif;font-weight:700;letter-spacing:.14em;
  text-transform:uppercase;font-size:26px;margin:0 0 10px}
.sub{font-size:16px;letter-spacing:.02em;color:#444;margin:0 0 6px}
.updated{font-family:'Karla',Arial,sans-serif;font-size:12px;letter-spacing:.08em;
  text-transform:uppercase;color:#888}
.tabs{display:flex;flex-wrap:wrap;justify-content:center;gap:10px;margin:0 0 36px}
.tabs button{font-family:'Karla',Arial,sans-serif;font-weight:700;font-size:12px;
  letter-spacing:.1em;text-transform:uppercase;background:#fff;color:#1b1b1b;
  border:2px solid #1b1b1b;border-radius:999px;padding:9px 18px;cursor:pointer}
.tabs button[aria-pressed=true]{background:#1b1b1b;color:#fff}
.day{margin:0 0 34px}
.day h2{font-family:'Karla',Arial,sans-serif;font-weight:700;font-size:13px;
  letter-spacing:.14em;text-transform:uppercase;margin:0 0 6px;padding-bottom:10px;
  border-bottom:1px solid #d9d9d9}
ul{list-style:none;margin:0;padding:0}
li{padding:16px 0;border-bottom:1px solid #eee}
li a{color:#1b1b1b;text-decoration:none;font-size:19px;line-height:1.35}
li a:hover{text-decoration:underline;text-underline-offset:3px}
.meta{margin-top:6px;font-family:'Karla',Arial,sans-serif;font-size:13px;color:#777}
.tag{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:3px;background:#f1ede3;
  color:#5a5040;font-size:11px;letter-spacing:.06em;text-transform:uppercase}
.empty{text-align:center;color:#777;padding:40px 0}
footer{margin-top:40px;text-align:center;font-family:'Karla',Arial,sans-serif;font-size:12px;color:#999}
@media (max-width:600px){
  .wrap{padding:28px 16px 40px} h1{font-size:20px;letter-spacing:.1em}
  li a{font-size:17px} .tag{margin-left:0;margin-top:6px}
  .meta{display:flex;flex-direction:column;align-items:flex-start}
}
"""

JS = """
document.querySelectorAll('.tabs button').forEach(function(b){
  b.addEventListener('click',function(){
    var f=b.dataset.filter;
    document.querySelectorAll('.tabs button').forEach(function(x){
      x.setAttribute('aria-pressed', x===b ? 'true' : 'false');});
    document.querySelectorAll('li[data-section]').forEach(function(li){
      li.hidden = f!=='all' && li.dataset.section!==f;});
    document.querySelectorAll('.day').forEach(function(d){
      d.hidden = !d.querySelector('li:not([hidden])');});
  });
});
"""


def day_label(d, today):
    if d == today:
        return "Today"
    if d == today - timedelta(days=1):
        return "Yesterday"
    return d.strftime("%A, %B %-d")


def build_page(articles: list[dict], now=None) -> str:
    now = (now or datetime.now(timezone.utc)).astimezone(TIMEZONE)
    today = now.date()

    days: dict = {}
    for a in articles:
        when = parse_iso(a.get("published")) or parse_iso(a["added"])
        local = when.astimezone(TIMEZONE)
        a["_local"] = local
        days.setdefault(local.date(), []).append(a)

    tabs = ['<button data-filter="all" aria-pressed="true">All</button>']
    for i, s in enumerate(SECTIONS):
        tabs.append(f'<button data-filter="s{i}" aria-pressed="false">{html.escape(s)}</button>')
    section_ids = {s: f"s{i}" for i, s in enumerate(SECTIONS)}

    body = []
    for d in sorted(days, reverse=True):
        rows = []
        for a in days[d]:
            sid = section_ids.get(a.get("section"), "s0")
            rows.append(
                f'<li data-section="{sid}">'
                f'<a href="{html.escape(a["link"])}" target="_blank" rel="noopener">'
                f'{html.escape(a["title"])}</a>'
                f'<div class="meta">{html.escape(a["source"])} &middot; '
                f'{a["_local"].strftime("%-I:%M %p")}'
                f'<span class="tag">{html.escape(a.get("section", ""))}</span></div></li>'
            )
        body.append(f'<section class="day"><h2>{day_label(d, today)}</h2>'
                    f'<ul>{"".join(rows)}</ul></section>')
    if not body:
        body.append('<p class="empty">No stories yet. Check back soon.</p>')

    updated = now.strftime("%B %-d, %Y at %-I:%M %p ET")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(PAGE_TITLE)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Karla:wght@400;700&family=Old+Standard+TT:wght@400;700&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header>
<h1>{html.escape(PAGE_TITLE)}</h1>
<p class="sub">{html.escape(PAGE_SUBTITLE)}</p>
<div class="updated">Updated {updated}</div>
</header>
<nav class="tabs">{"".join(tabs)}</nav>
{"".join(body)}
<footer>Headlines link to the original publishers. Updated automatically each morning.</footer>
</div>
<script>{JS}</script>
</body>
</html>
"""


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    print("Collecting articles...")
    archive = update_archive(load_archive())
    DATA_FILE.write_text(json.dumps(archive, indent=1, ensure_ascii=False), encoding="utf-8")
    PAGE_FILE.write_text(build_page(archive), encoding="utf-8")
    print(f"Wrote {PAGE_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
