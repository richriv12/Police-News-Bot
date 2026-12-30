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
        '"officer charged" OR "officer indicted" OR "officer arrested"',
        '"deputy charged" OR "deputy indicted" OR "deputy arrested"',
        '"officer fired" OR "officer suspended" OR "officer decertified"',
        '"internal affairs" police',
        '"body camera" police shooting',
        '"use of force" police investigation',
    ],
    "Lawsuits & Settlements": [
        'police lawsuit settlement',
        '"civil rights lawsuit" police',
        '"false arrest" OR "wrongful arrest" lawsuit',
        '"wrongful death" lawsuit police',
        '"excessive force" lawsuit',
        '"wrongful conviction" settlement',
        '"consent decree" police',
    ],
}

PAGE_TITLE = "Police Accountability News"
PAGE_SUBTITLE = "Stories from across the United States on police misconduct and accountability"
ARCHIVE_DAYS = 7             # how many days of stories stay on the page
MAX_NEW_PER_SECTION = 20     # cap on new stories added per section per run
TIMEZONE = ZoneInfo("America/New_York")

# Sources that are usually noise or non-U.S. outlets (matched against the
# source name and website, spaces ignored).
BLOCKED_SOURCES = {
    "openpr.com", "einpresswire", "prnewswire", "globenewswire", "yahoo finance",
    "facebook", "howl.link", "newsbreak", "rediff", "timescolonist",
    "israelnationalnews", "israel national news", "geo.tv", "geo news", "thewire",
    "assamtribune", "newsmobile", "iol.co.za", "essexlive", "ukrmedia",
    "mindanao", "newagebd", "new age bd", "cyprus", "mwanzo", "redditch",
    "arynews", "24newshd", "24 news hd", "patrika", "dawn.com", "tribune.com.pk",
    "hindustan", "ndtv", "timesofindia", "times of india", "news24", "sowetan",
    "weirdkaya", "dailytrust", "daily trust", "ua.news", "russpain", "urdupoint",
    "enca", "kalingatv", "ayradvertiser", "ayr advertiser", "jpost", "jerusalem post",
    "bianet", "thesouthfirst", "south first", "aima media", "attackofthefanboy",
    "attack of the fanboy", "magzter", "troypoint", "yahoo news canada",
    "ca.news.yahoo", "uk.news.yahoo", "punchng", "vanguardngr", "thestar.com.my",
}

# Exact outlet names to skip (for short names that could match other words).
BLOCKED_SOURCE_NAMES = {"iol", "dawn", "the hindu", "geo news", "ary news", "bbc news",
                        "the guardian", "sky news", "cbc", "ctv news", "global news"}

# Only keep stories from websites ending in one of these (drops .co.uk, .in,
# .co.za, .ca and other foreign domains).
ALLOWED_TLDS = {"com", "org", "net", "gov", "us", "edu", "news", "tv", "info",
                "co", "io", "media", "today", "press", "law"}

# Headlines mentioning these places are almost always non-U.S. stories.
FOREIGN_WORDS = [
    # countries and regions
    "india", "pakistan", "bangladesh", "nepal", "sri lanka", "afghanistan", "iran", "iraq",
    "syria", "israel", "gaza", "west bank", "palestine", "saudi", "yemen", "egypt", "libya",
    "tunisia", "morocco", "algeria", "nigeria", "ghana", "kenya", "uganda", "tanzania",
    "rwanda", "ethiopia", "somalia", "sudan", "zimbabwe", "zambia", "south africa",
    "cameroon", "congo", "britain", "england", "scotland", "wales", "ireland",
    "northern ireland", "france", "germany", "italy", "spain", "portugal", "netherlands",
    "belgium", "switzerland", "austria", "poland", "ukraine", "russia", "belarus",
    "romania", "hungary", "greece", "cyprus", "sweden", "norway", "denmark",
    "finland", "canada", "australia", "new zealand", "brazil", "argentina", "chile",
    "colombia", "venezuela", "ecuador", "bolivia", "china", "hong kong", "taiwan", "japan",
    "korea", "philippines", "malaysia", "singapore", "indonesia", "thailand", "vietnam",
    "cambodia", "myanmar",
    # nationalities
   
   
    "south african", "british", "scottish",
    "welsh",
    "russian",
    "turkish", "canadian",
    "australian",
   
   
    # foreign cities, states and provinces that show up in police news
    "delhi", "mumbai", "kolkata", "bengaluru", "hyderabad", "chennai", "rajasthan",
    "gujarat", "punjab", "kerala", "karnataka", "tamil", "uttar pradesh", "bihar",
    "lahore", "karachi", "islamabad", "peshawar", "rawalpindi", "khyber", "sindh",
    "dhaka", "kathmandu", "kabul", "tehran", "baghdad", "jerusalem", "tel aviv",
    "cairo", "lagos", "abuja", "nairobi", "kampala", "accra", "johannesburg",
    "cape town", "durban", "pietermaritzburg", "kwazulu", "gauteng", "soweto",
    "birmingham uk", "kent police",
    "yorkshire", "ayrshire", "edinburgh", "belfast",
    "madrid", "barcelona", "istanbul", "ankara", "kocaeli",
    "moscow", "kyiv", "kiev", "lviv", "limassol", "toronto", "vancouver", "montreal",
    "quebec", "alberta", "manitoba", "saskatchewan", "nova scotia",
    "grande prairie", "sydney", "brisbane", "queensland",
    "manila", "mindanao", "jakarta", "bangkok", "seoul", "jeju", "tokyo", "beijing",
    "shanghai", "johor", "kuala lumpur", "selangor", "penang",
    # foreign police forces and terms
    "rcmp", "garda", "gardai", "scotland yard", "met police", "police scotland",
    "guardia civil", "carabinieri", "gendarmerie", "saps", "nscdc", "efcc", "pnp",
    "home guard", "idf", "ministry of internal affairs", "constabulary", "parliament",
    "naseebo", "fata", "tvk", "afcon",
]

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
        src_el = item.find("source")
        source_url = (src_el.get("url") if src_el is not None else "") or ""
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
            "source_url": source_url,
            "published": published.astimezone(timezone.utc).isoformat() if published else None,
        })
    return articles


def word_set(title: str) -> set:
    return {w for w in re.sub(r"[^a-z0-9]+", " ", title.lower()).split() if len(w) > 2}


def is_duplicate(a: dict, seen_links: set, seen_words: list) -> bool:
    if a["link"] in seen_links:
        return True
    w = word_set(a["title"])
    for other in seen_words:
        if w and other and len(w & other) / len(w | other) >= 0.7:
            return True
    return False


def normalize(title: str) -> str:
    """Key used to spot the same story syndicated under slightly different titles."""
    t = re.sub(r"[^a-z0-9]+", " ", title.lower())
    words = [w for w in t.split() if len(w) > 2]
    return " ".join(words[:10])


def is_blocked(source: str, source_url: str = "") -> bool:
    if source.strip().lower() in BLOCKED_SOURCE_NAMES:
        return True
    s = (source + " " + source_url).lower().replace(" ", "")
    return any(b.replace(" ", "") in s for b in BLOCKED_SOURCES)


# --- Relevance filter -------------------------------------------------------
# A story is kept only if its headline (1) is about police, (2) is about
# accountability (misconduct, force, lawsuits, discipline...), (3) isn't a story
# where the officer is the victim, and (4) isn't from or about another country.

POLICE = (r"police|officers?|cops?|deputy|deputies|sheriff'?s?|troopers?|"
          r"law enforcement|detectives?|sergeant|lieutenant|constables?|"
          r"corrections officers?|jailers?|[A-Z]{1,4}PD")
POLICE_RE = re.compile(rf"\b({POLICE})\b", re.I)

ACCOUNTABILITY_RE = re.compile(
    r"\b(misconduct|excessive force|use[- ]of[- ]force|brutality|wrongful(ly)?|"
    r"civil rights|internal affairs|body[- ]?cam(era)?s?|dash[- ]?cam|footage|"
    r"consent decree|oversight|review board|accountability|corruption|corrupt|"
    r"decertif\w*|tort claim|malicious prosecution|false arrest|unlawful(ly)?|"
    r"police shooting|officer[- ]involved|shot by (police|an? officer|deputies)|"
    r"killed by (police|an? officer|deputies)|in[- ]custody death|died in custody|"
    r"chokehold|taser|tased|racial profiling|qualified immunity|"
    r"lawsuits?|sues|sued|suing|settles?|settled|settlements?|verdicts?|jury|"
    r"damages|awarded|federal suit|civil suit|sue|reinstated?|demoted|retaliat\w*|"
    r"discipline|disciplinary|viral (video|arrest))\b", re.I)

# Terms that are about police accountability on their own, even when the
# headline never says "police" (e.g. "City settles excessive force suit").
STANDALONE_RE = re.compile(
    r"\b(excessive force|use[- ]of[- ]force|police brutality|police misconduct|"
    r"police shooting|officer[- ]involved|body[- ]?cam(era)? footage|"
    r"wrongful(ly)? (arrest(ed)?|conviction|convicted|imprisonment|incarceration)|"
    r"false arrest|malicious prosecution|qualified immunity|racial profiling|"
    r"chokehold|consent decree|internal affairs)\b", re.I)

# Discipline/criminal words only count when an officer is the one being acted on,
# e.g. "Dallas officer arrested" but not "Police arrest two suspects".
OFFICER_SUBJECT_RE = re.compile(
    rf"\b(officers?|cops?|deputy|deputies|troopers?|sergeant|detectives?|"
    rf"lieutenant|police chief|sheriff|jailers?)\b(?:\W+\w+){{0,5}}?\W+"
    rf"(arrested|charged|indicted|fired|suspended|terminated|convicted|sentenced|"
    rf"resigns?|resigned|placed on leave|on leave|disciplined|demoted|accused|"
    rf"under investigation|investigated|pleads?|pleaded|guilty)\b", re.I)
INVESTIGATION_RE = re.compile(
    rf"\b(investigation|probe|inquiry|review|audit)\b\W+(into|of)\b(?:\W+\w+){{0,6}}?"
    rf"\W+({POLICE}|department)\b", re.I)

# The officer is the victim or the police are just reporting a crime.
VICTIM_RE = re.compile(
    r"\b(officers?|cops?|deputy|deputies|troopers?)\s+(were\s+|was\s+|is\s+)?"
    r"(shot|injured|hurt|hospitalized|hit|struck|killed|stabbed|attacked|assaulted|"
    r"wounded|dragged|rammed)\b"
    r"|\b(assault(ing|ed)?|attack(ing|ed)?|battery|shooting|firing)\s+(on|at)\s+(an?\s+)?"
    r"(police|officers?|deputy|deputies|law enforcement)"
    r"|\b(fleeing|fled|flee|crash(ed|ing)? into|ramm?(ed|ing))\s+(from\s+)?(police|an?\s+officer)"
    r"|\bsuspects?\s+opens?\s+fire|\bopened fire on\b|\bbribe (offer )?to\b", re.I)

FOREIGN_RE = re.compile(
    r"(?<!new )\b(" + "|".join(re.escape(w) for w in FOREIGN_WORDS) + r")\b"
    r"|(?<!New )\bMexico\b"
    r"|\bR\s?\d{1,3}[ ,]\d{3}\b"          # South African rand amounts, e.g. R5 000
    r"|\b(rupees?|crore|lakh|naira|ringgit|shillings?|pesos)\b"
    r"|[£€₹₦]", re.I)
FOREIGN_CASE_RE = re.compile(r"\bU\.K\.?(?=\W|$)|\bUK\b|\bMPs?\b|\bPM\b")


def is_foreign(title: str, source: str, source_url: str) -> bool:
    # Letters from non-Latin alphabets (Korean, Arabic, etc.) mean a foreign
    # outlet; curly quotes and dashes are fine.
    if any(ord(c) > 0x24F and c.isalpha() for c in title + source):
        return True
    if FOREIGN_CASE_RE.search(title):
        return True
    t = re.sub(r"\b(UK|MPs?|PM)\b", "", title)   # handled case-sensitively above
    t = re.sub(r"\bU\.K\.?", "", t)
    if FOREIGN_RE.search(t):
        return True
    if source_url:
        host = urllib.parse.urlparse(source_url).hostname or ""
        tld = host.rsplit(".", 1)[-1].lower() if "." in host else ""
        if tld and tld not in ALLOWED_TLDS:
            return True
    return False


# "Officer" in these jobs isn't police ("financial officer", "CIA officer"...).
NON_POLICE_OFFICER_RE = re.compile(
    r"\b(financial|finance|legion|cia|idf|army|navy|naval|military|marine|air force|"
    r"compliance|executive|operating|technology|information|medical|health|religious|"
    r"loan|election|elections|bank|union|petty|warrant|"
    r"fire|code enforcement|animal control|parking|traffic enforcement|bylaw)\s+officers?\b",
    re.I)
STRONG_POLICE_RE = re.compile(
    r"\b(police|cops?|deputy|deputies|sheriff'?s?|troopers?|law enforcement|"
    r"[A-Z]{1,4}PD|police officers?)\b", re.I)


def is_relevant(title: str) -> bool:
    if NON_POLICE_OFFICER_RE.search(title) and not STRONG_POLICE_RE.search(title):
        return False
    if VICTIM_RE.search(title):
        return False
    if STANDALONE_RE.search(title):
        return True
    if not POLICE_RE.search(title):
        return False
    return bool(ACCOUNTABILITY_RE.search(title) or OFFICER_SUBJECT_RE.search(title)
                or INVESTIGATION_RE.search(title))


def keep(a: dict) -> bool:
    return (is_relevant(a["title"])
            and not is_foreign(a["title"], a["source"], a.get("source_url", ""))
            and not is_blocked(a["source"], a.get("source_url", "")))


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

    # Drop anything too old, and re-check older stories against the current
    # filters so tightening a filter also cleans up what's already on the page.
    kept = [a for a in archive
            if (parse_iso(a.get("published")) or parse_iso(a["added"])) >= cutoff
            and keep(a)]
    # Remove duplicates already on the page, keeping the earliest copy.
    seen_links, seen_words, deduped = set(), [], []
    for a in sorted(kept, key=lambda a: a["added"]):
        if is_duplicate(a, seen_links, seen_words):
            continue
        seen_links.add(a["link"]); seen_words.append(word_set(a["title"]))
        deduped.append(a)
    kept = deduped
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
                if not keep(a):
                    continue
                if is_duplicate(a, seen_links, seen_words):
                    continue
                seen_links.add(a["link"]); seen_words.append(word_set(a["title"]))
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
