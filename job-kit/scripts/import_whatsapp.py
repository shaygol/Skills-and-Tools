#!/usr/bin/env python3
"""Import job postings from a WhatsApp group chat export (.txt or .zip) into postings.jsonl.

Supports both Android (`DD/MM/YYYY, HH:MM - Sender: Msg`) and iOS (`[DD/MM/YYYY, HH:MM:SS] Sender: Msg`)
export formats, Hebrew and English messages, date filtering (`--days`), chatter filtering, and
best-effort extraction of title, company, Israeli city location, work mode, and job links.

Standard library only.

Usage:
    python import_whatsapp.py --export "WhatsApp Chat.zip" --out "<Triage folder>/postings"
        [--group "Group Name"] [--days 14] [--since YYYY-MM-DD] [--min-chars 80] [--all]
"""
import argparse
import datetime
import hashlib
import os
import re
import sys
import urllib.parse
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import refuse_inside_skill
import postings_io

# Invisible directional / BOM characters WhatsApp inserts around timestamps and RTL text.
_BIDI_RE = re.compile(r"[\ufeff\u200e\u200f\u202a-\u202e\u2066-\u2069]")

# Android: "01/12/2026, 10:15 - Sender: text" or "12/1/26, 10:15 AM - Sender: text" or "01.12.2026, 10:15 - ..."
_ANDROID_RE = re.compile(
    r"^(\d{1,2}[./]\d{1,2}[./]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?)\s*[-–]\s*(.*)$"
)
# iOS / WhatsApp Desktop: "[01/12/2026, 10:15:32] Sender: text" or "[12/1/26, 8:28:43 AM] - Sender: text"
_IOS_RE = re.compile(
    r"^\[(\d{1,2}[./]\d{1,2}[./]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?)\]\s*(?:[-–]\s*)?(.*)$"
)

_SYSTEM_PATTERNS = re.compile(
    r"(?i)("
    r"messages and calls are end-to-end encrypted|"
    r"joined using this group|joined via invite link|"
    r"created group|changed the subject|changed this group|added you|removed |"
    r"this message was deleted|you deleted this message|<media omitted>|image omitted|video omitted|sticker omitted|"
    r"הודעות ושיחות מוצפנות|הצטרף באמצעות|הצטרפה באמצעות|יצר את הקבוצה|יצרה את הקבוצה|"
    r"שינה את נושא|שינתה את נושא|הודעה זו נמחקה|המדיה הושמטה|תמונה הושמטה|סרטון הושמט"
    r")"
)

_JOB_URL_RE = re.compile(
    r"https?://[^\s<>\"'\)\]]+",
    re.I,
)
_JOB_DOMAIN_RE = re.compile(
    r"(linkedin\.com/jobs|greenhouse\.io|lever\.co|ashbyhq\.com|comeet\.com|"
    r"myworkdayjobs\.com|smartrecruiters\.com|drushim\.co\.il|alljobs\.co\.il|"
    r"jobmaster\.co\.il|careers\.|jobs\.|apply)",
    re.I,
)

_JOB_SIGNALS_RE = re.compile(
    r"(?i)("
    r"דרוש|דרושה|דרושים|דרושות|משרה|מגייסים|מגייסת|מגייס|קורות חיים|קו\"ח|קו''ח|"
    r"שנות ניסיון|שנת ניסיון|ניסיון ב|הייטק|מפתח|מפתחת|מהנדס|מהנדסת|ארכיטקט|"
    r"\bhiring\b|\blooking for\b|\bopen role\b|\bopen position\b|\brequirements\b|"
    r"\byears of experience\b|\bapply\b|\bengineer\b|\bdeveloper\b|\barchitect\b|\bcv\b|\bresume\b"
    r")"
)

# Map Hebrew & English city names to canonical English names (additional cities loaded from data/israel-rail.md).
_CITY_PATTERNS = [
    (r"(?:תל[\s\-]?אביב|ת\"א|ת״א|\btel[\s\-]?aviv\b|\btlv\b)", "Tel Aviv"),
    (r"(?:הרצליה|\bherzliya\b|\bherzelia\b)", "Herzliya"),
    (r"(?:רעננה|\bra'?anana\b)", "Ra'anana"),
    (r"(?:פתח[\s\-]?תקווה|פ\"ת|פ״ת|\bpetah[\s\-]?tikva\b|\bpetach[\s\-]?tikva\b)", "Petah Tikva"),
    (r"(?:רמת[\s\-]?גן|\bramat[\s\-]?gan\b)", "Ramat Gan"),
    (r"(?:חיפה|\bhaifa\b)", "Haifa"),
    (r"(?:יקנעם|\byokneam\b)", "Yokneam"),
    (r"(?:ירושלים|\bjerusalem\b)", "Jerusalem"),
    (r"(?:רחובות|\brehovot\b)", "Rehovot"),
    (r"(?:כפר[\s\-]?סבא|\bkfar[\s\-]?saba\b)", "Kfar Saba"),
    (r"(?:הוד[\s\-]?השרון|\bhod[\s\-]?hasharon\b)", "Hod HaSharon"),
    (r"(?:נתניה|\bnetanya\b)", "Netanya"),
    (r"(?:לוד|\blod\b)", "Lod"),
    (r"(?:רמלה|\bramla\b)", "Ramla"),
    (r"(?:אשקלון|\bashkelon\b)", "Ashkelon"),
    (r"(?:שדרות|\bsderot\b)", "Sderot"),
    (r"(?:קיסריה|\bcaesarea\b)", "Caesarea"),
    (r"(?:מודיעין|\bmodi'?in\b)", "Modi'in"),
    (r"(?:חולון|\bholon\b)", "Holon"),
    (r"(?:בני[\s\-]?ברק|\bbnei[\s\-]?brak\b)", "Bnei Brak"),
]

_RAIL_CITIES_CACHE = None


def _rail_cities():
    """Load canonical English city names from data/israel-rail.md once."""
    global _RAIL_CITIES_CACHE
    if _RAIL_CITIES_CACHE is not None:
        return _RAIL_CITIES_CACHE
    rail_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "israel-rail.md")
    cities = []
    if os.path.isfile(rail_path):
        for line in open(rail_path, encoding="utf-8", errors="replace"):
            m = re.match(r"^\|\s*([^|]+?)\s*\|", line)
            if m:
                c = m.group(1).strip()
                if c and c.lower() not in ("city", "---") and not c.startswith("-"):
                    cities.append(c)
    _RAIL_CITIES_CACHE = list(dict.fromkeys(cities))
    return _RAIL_CITIES_CACHE


def read_export_text(export_path):
    """Read raw chat text from a .txt file or a WhatsApp .zip export."""
    if not os.path.isfile(export_path):
        raise FileNotFoundError(f"Export file not found: {export_path}")
    if export_path.lower().endswith(".zip"):
        with zipfile.ZipFile(export_path) as z:
            txts = [n for n in z.namelist() if n.lower().endswith(".txt") and not n.startswith("__MACOSX/")]
            if not txts:
                raise ValueError(f"No .txt chat file found inside {export_path}")
            # Prefer _chat.txt or largest .txt
            txts.sort(key=lambda n: (os.path.basename(n).lower() != "_chat.txt", -z.getinfo(n).file_size))
            return z.read(txts[0]).decode("utf-8-sig", "replace")
    with open(export_path, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def parse_date(date_str, mdy=False):
    """Parse DD/MM/YYYY, DD.MM.YYYY, or M/D/YY into datetime.date."""
    parts = re.split(r"[./]", date_str.strip())
    if len(parts) != 3:
        return None
    a, b, y = int(parts[0]), int(parts[1]), int(parts[2])
    if y < 100:
        y += 2000
    # Disambiguate DD/MM vs MM/DD when one part > 12.
    if a > 12:
        day, month = a, b
    elif b > 12:
        month, day = a, b
    elif mdy:
        month, day = a, b
    else:
        day, month = a, b
    try:
        return datetime.date(y, month, day)
    except ValueError:
        return None


def parse_messages(text, mdy=False):
    """Parse a WhatsApp export into a list of dicts: {date, sender, body}."""
    messages = []
    cur = None
    for raw_line in text.splitlines():
        line = _BIDI_RE.sub("", raw_line)
        m = _ANDROID_RE.match(line) or _IOS_RE.match(line)
        if m:
            has_ampm = bool(re.search(r"[APap][Mm]", m.group(2)))
            dt = parse_date(m.group(1), mdy=(mdy or has_ampm))
            rest = m.group(3)
            if dt and ": " in rest:
                sender, body = rest.split(": ", 1)
                if cur:
                    messages.append(cur)
                cur = {"date": dt, "sender": sender.strip(), "body": body.rstrip()}
                continue
            elif dt:
                # System message without "Sender: body"
                if cur:
                    messages.append(cur)
                cur = None
                continue
        if cur is not None:
            cur["body"] += "\n" + line.rstrip()
    if cur:
        messages.append(cur)
    for msg in messages:
        msg["body"] = msg["body"].strip()
    return messages


_TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "refid", "trackingid", "ebp", "trk"}


def clean_url(url):
    url = html_unescape_url(url).rstrip(".,;:!?)]}")
    m = re.search(r"(https?://(?:www\.)?linkedin\.com/jobs/view/\d+)", url, re.I)
    if m:
        return m.group(1) + "/"
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.query:
            kept = [
                (k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
                if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
            ]
            url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(kept), ""))
    except ValueError:
        pass
    return url


def html_unescape_url(url):
    return (url or "").replace("&amp;", "&").strip()


def extract_link(body):
    urls = _JOB_URL_RE.findall(body)
    if not urls:
        return ""
    for u in urls:
        if _JOB_DOMAIN_RE.search(u):
            return clean_url(u)
    return clean_url(urls[0])


def is_job_posting(body, min_chars=80):
    if not body or _SYSTEM_PATTERNS.search(body):
        return False
    has_job_url = any(_JOB_DOMAIN_RE.search(u) for u in _JOB_URL_RE.findall(body))
    if has_job_url and len(body) >= 30:
        return True
    if len(body) < min_chars:
        return False
    return bool(_JOB_SIGNALS_RE.search(body))


def extract_title(body):
    for raw in body.splitlines():
        line = raw.strip()
        if not line or _JOB_URL_RE.fullmatch(line):
            continue
        # Strip leading emojis, stars, bullets, and common prefixes
        line = re.sub(r"^[\W_]+", "", line, flags=re.UNICODE).strip()
        line = re.sub(r"^(?:משרה|תפקיד|דרוש/ה|דרושים|דרוש|דרושה|role|position|title)\s*[:\-–]\s*", "", line, flags=re.I).strip()
        if len(line) >= 4:
            return line[:110]
    return "WhatsApp Job Posting"


def extract_company(body):
    m = re.search(r"(?im)^[\W_]*(?:חברה|בחברה|company)\s*[:\-–]\s*([^\n,|]{2,60})", body)
    if m:
        return m.group(1).strip()
    m = re.search(r"(?:בחברת|לחברת)[ \t]+([A-Za-z0-9א-ת&.\- ]{2,40})", body)
    if m:
        return m.group(1).strip(" .,-:")
    m = re.search(r"\b(?:at|@)[ \t]+([A-Z][A-Za-z0-9&.\-]{1,30}(?:[ \t]+[A-Z][A-Za-z0-9&.\-]{1,20})?)", body)
    if m:
        return m.group(1).strip()
    return ""


def extract_location(body):
    found = []
    for pat, canon in _CITY_PATTERNS:
        if re.search(pat, body, re.I):
            if canon not in found:
                found.append(canon)
    for city in _rail_cities():
        if city not in found and re.search(r"\b" + re.escape(city) + r"\b", body, re.I):
            found.append(city)
    if found:
        return ", ".join(found[:3])
    if re.search(r"(?:מרכז|המרכז|\bcenter\b)", body, re.I):
        return "Center District, Israel"
    if re.search(r"(?:דרום|הדרום|\bsouth\b)", body, re.I):
        return "South District, Israel"
    return ""


def extract_mode(body):
    if re.search(r"(?:מרחוק|מהבית בלבד|100%\s*מהבית|\bfully remote\b|\bremote\b)", body, re.I):
        if re.search(r"(?:היבריד|\bhybrid\b)", body, re.I):
            return "Hybrid"
        return "Remote"
    if re.search(r"(?:היבריד|\bhybrid\b)", body, re.I):
        m = re.search(r"(\d)\s*(?:ימים|days?)", body, re.I)
        return f"Hybrid ({m.group(0)})" if m else "Hybrid"
    if re.search(r"(?:משרה מלאה מהמשרד|פרונטלי|\bon[\-\s]?site\b)", body, re.I):
        return "Onsite"
    return "unknown"


def make_id(dt, body):
    norm = re.sub(r"\s+", " ", body.strip().lower())[:250]
    digest = hashlib.sha1(f"{dt.isoformat()}|{norm}".encode("utf-8")).hexdigest()[:10]
    return f"wa-{digest}"


def import_chat(export_path, out_folder, group="", days=14, since=None, min_chars=80, keep_all=False, mdy=False, today=None):
    refuse_inside_skill(out_folder)
    text = read_export_text(export_path)
    messages = parse_messages(text, mdy=mdy)

    cutoff = None
    if since:
        cutoff = datetime.date.fromisoformat(since)
    elif days and days > 0:
        ref = today or datetime.date.today()
        cutoff = ref - datetime.timedelta(days=days)

    source = f"whatsapp:{group}" if group else "whatsapp"
    have = postings_io.known_ids(out_folder)

    stats = {"parsed": len(messages), "in_range": 0, "matched": 0, "saved": 0, "skipped_dup": 0}
    for msg in messages:
        if cutoff and msg["date"] < cutoff:
            continue
        stats["in_range"] += 1
        body = msg["body"]
        if not keep_all and not is_job_posting(body, min_chars=min_chars):
            continue
        if keep_all and (not body or _SYSTEM_PATTERNS.search(body) or len(body) < min_chars):
            continue
        stats["matched"] += 1
        jid = make_id(msg["date"], body)
        if jid in have:
            stats["skipped_dup"] += 1
            continue
        rec = {
            "id": jid,
            "title": extract_title(body),
            "company": extract_company(body) or (f"WhatsApp ({group})" if group else "WhatsApp"),
            "location": extract_location(body),
            "mode": extract_mode(body),
            "posted": msg["date"].isoformat(),
            "link": extract_link(body),
            "source": source,
            "body": body,
        }
        postings_io.add(out_folder, rec)
        have.add(jid)
        stats["saved"] += 1
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", required=True, help="Path to WhatsApp exported .txt or .zip file")
    ap.add_argument("--out", required=True, help="Target postings folder (writes postings.jsonl)")
    ap.add_argument("--group", default="", help="Optional group label for the source field")
    ap.add_argument("--days", type=int, default=14, help="Keep messages from the last N days (0 = all; default 14)")
    ap.add_argument("--since", default="", help="Keep messages on or after YYYY-MM-DD (overrides --days)")
    ap.add_argument("--min-chars", type=int, default=80, help="Minimum message length without a job URL (default 80)")
    ap.add_argument("--all", dest="keep_all", action="store_true", help="Skip job-keyword filter; keep all non-system messages")
    ap.add_argument("--mdy", action="store_true", help="Treat ambiguous dates (e.g. 04/05/2026) as MM/DD/YYYY")
    a = ap.parse_args()

    stats = import_chat(
        export_path=a.export,
        out_folder=a.out,
        group=a.group,
        days=a.days,
        since=a.since or None,
        min_chars=a.min_chars,
        keep_all=a.keep_all,
        mdy=a.mdy,
    )
    print(
        f"[whatsapp] parsed={stats['parsed']} in_range={stats['in_range']} "
        f"matched={stats['matched']} saved={stats['saved']} skipped_dup={stats['skipped_dup']}"
    )


if __name__ == "__main__":
    main()
