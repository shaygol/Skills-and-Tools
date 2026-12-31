#!/usr/bin/env python3
"""Fetch job postings from public Telegram channels (https://t.me/s/<channel>) into postings.jsonl.

Read-only, no login or Telegram API token required. Uses IPv4 (with curl -4 fallback on Windows
when ISP/router IPv6 or TLS resets occur), paginates backward via ?before=<msg_id> until --days
is reached, filters out non-job chatter, extracts title, company, normalized Israeli city, work
mode, and clean job links, and writes `tg-<channel>-<msg_id>` records to postings.jsonl.

Standard library only.

Usage:
    python fetch_telegram.py --channel hitech_jobs_in_israel --out "<Triage folder>/postings" [--days 14]
    python fetch_telegram.py --config "<jobs folder>/job-kit.config.md" --out "<Triage folder>/postings" [--days 14]
"""
import argparse
import datetime
import html as html_lib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import refuse_inside_skill
import import_whatsapp as wa
import postings_io

_MSG_SPLIT_RE = re.compile(r'<div class="tgme_widget_message_wrap\b')
_POST_ID_RE = re.compile(r'data-post="([^"/]+)/(\d+)"')
_TIME_RE = re.compile(r'<time[^>]+datetime="(\d{4}-\d{2}-\d{2})')
_TEXT_RE = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S)
_HREF_RE = re.compile(r'href="(https?://[^"]+)"', re.I)
_TAG_RE = re.compile(r'<[^>]+>')
_BR_RE = re.compile(r'<br\s*/?>', re.I)


def normalize_channel(raw):
    """Turn '@foo', 'https://t.me/s/foo', or 't.me/foo' into 'foo'."""
    s = raw.strip().strip("\"'")
    s = re.sub(r"^https?://(?:www\.)?t\.me/(?:s/)?", "", s, flags=re.I)
    s = s.lstrip("@").split("?")[0].strip("/")
    return s


def load_channels_from_config(config_path):
    """Read optional `telegram:` list from job-kit.config.md."""
    if not config_path or not os.path.isfile(config_path):
        return []
    text = open(config_path, encoding="utf-8", errors="replace").read()
    channels = []
    in_tg = False
    for raw in text.splitlines():
        line = raw.split("  #")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^telegram:\s*$", line):
            in_tg = True
            continue
        if in_tg and not line.startswith(" "):
            in_tg = False
        if in_tg:
            m = re.match(r"^\s*-\s*(?:channel:\s*)?(.+)$", line)
            if m:
                ch = normalize_channel(m.group(1))
                if ch and not ch.startswith("+"):
                    channels.append(ch)
    return list(dict.fromkeys(channels))


def fetch_html(url, timeout=15):
    """Fetch a public Telegram preview page over IPv4 (urllib first, curl -4 fallback)."""
    orig_getaddrinfo = socket.getaddrinfo

    def ipv4_only(host, port, family=0, type=0, proto=0, flags=0):
        return orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "en-US,en;q=0.9,he;q=0.8",
        },
    )
    try:
        socket.getaddrinfo = ipv4_only
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError):
        curl = shutil.which("curl.exe") or shutil.which("curl")
        if not curl:
            raise
        proc = subprocess.run(
            [curl, "-4", "-L", "-s", "-S", "--max-time", str(timeout), url],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0 or not proc.stdout:
            raise RuntimeError(f"curl failed ({proc.returncode}): {proc.stderr.strip()}")
        return proc.stdout
    finally:
        socket.getaddrinfo = orig_getaddrinfo


_DIGEST_ITEM_RE = re.compile(
    r'🔹.*?<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>\s*<br\s*/?>\s*(.*?)(?=<br\s*/?>\s*<br\s*/?>|$)',
    re.S | re.I,
)


def parse_digest_items(raw_inner):
    """Split multi-job Telegram digest posts (🔹 <a href>Title</a> / 🏢 Company · 📍 Location) into individual items."""
    items = []
    for m in _DIGEST_ITEM_RE.finditer(raw_inner):
        link = wa.clean_url(html_lib.unescape(m.group(1)))
        title = html_lib.unescape(_TAG_RE.sub("", m.group(2))).strip()
        meta_txt = html_lib.unescape(_TAG_RE.sub("", _BR_RE.sub(" ", m.group(3)))).strip()
        meta_txt = wa._BIDI_RE.sub("", meta_txt)
        parts = [p.strip() for p in re.split(r"\s*·\s*", meta_txt) if p.strip()]
        company, location, years = "", "", ""
        for p in parts:
            if "🏢" in p:
                company = p.replace("🏢", "").strip()
            elif "📍" in p:
                location = p.replace("📍", "").strip()
            elif "🧑" in p:
                years = p.replace("🧑", "").strip()
        if title and company:
            mode = wa.extract_mode(location + " " + title)
            clean_loc = re.sub(r"\s*\((?:Remote|Hybrid|On-?site)\)\s*", "", location, flags=re.I).strip()
            norm_loc = wa.extract_location(clean_loc) or clean_loc
            body_lines = [f"{title} at {company}", f"Location: {location or norm_loc}"]
            if years:
                body_lines.append(f"Experience: {years}")
            body_lines.append(f"Link: {link}")
            items.append({
                "title": title,
                "company": company,
                "location": norm_loc,
                "mode": mode,
                "link": link,
                "body": "\n".join(body_lines),
            })
    return items if len(items) >= 2 else []


def parse_channel_page(page_html, default_channel=""):
    """Parse Telegram t.me/s/<channel> HTML into a list of {channel, msg_id, date, body, links, digest_items}."""
    chunks = _MSG_SPLIT_RE.split(page_html)
    out = []
    for chunk in chunks[1:]:
        pm = _POST_ID_RE.search(chunk)
        tm = _TIME_RE.search(chunk)
        xm = _TEXT_RE.search(chunk)
        if not pm or not xm:
            continue
        ch = pm.group(1) or default_channel
        msg_id = int(pm.group(2))
        dt = datetime.date.fromisoformat(tm.group(1)) if tm else None
        raw_inner = xm.group(1)
        links = [html_lib.unescape(u) for u in _HREF_RE.findall(raw_inner)]
        text = _BR_RE.sub("\n", raw_inner)
        text = _TAG_RE.sub("", text)
        text = html_lib.unescape(text).strip()
        if not text:
            continue
        out.append({
            "channel": ch, "msg_id": msg_id, "date": dt, "body": text,
            "links": links, "digest_items": parse_digest_items(raw_inner),
        })
    return out


def pick_link(links, body, channel, msg_id):
    for u in links:
        if "t.me/" not in u.lower() and wa._JOB_DOMAIN_RE.search(u):
            return wa.clean_url(u)
    body_link = wa.extract_link(body)
    if body_link and "t.me/" not in body_link.lower():
        return body_link
    for u in links:
        if "t.me/" not in u.lower():
            return wa.clean_url(u)
    return f"https://t.me/{channel}/{msg_id}"


_JSONLD_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
_GENERIC_INDEX_RE = re.compile(r"^/?(?:[a-z]{2}/)?(?:careers?|jobs?|open-positions?|join-us)?/?$", re.I)
_COMEET_UID_RE = re.compile(r'company[-_]uid["\']?\s*[:=]\s*["\']([0-9A-F]{2}\.[0-9A-F]{3})["\']', re.I)
_COMEET_TOKEN_RE = re.compile(r'token["\']?\s*[:=]\s*["\']([0-9A-F]{16,})["\']', re.I)
_COMEET_POS_RE = re.compile(r'(?:position-|/)([0-9A-F]{2})[._]([0-9A-F]{3})(?:[/?#]|$)', re.I)
_JD_SECTION_RE = re.compile(r'(?:requirements?|responsibilities|qualifications|about the role|what you.?ll do|דרישות)', re.I)


def is_direct_job_url(url):
    """Return True if url looks like a specific job page rather than a generic /careers/ index."""
    if not url or "t.me/" in url.lower():
        return False
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    if _GENERIC_INDEX_RE.match(parts.path or "") and not parts.query:
        return False
    return True


def _clean_html_text(raw_html):
    txt = re.sub(r"(?is)<(?:script|style|noscript|svg)\b[^>]*>.*?</(?:script|style|noscript|svg)>", " ", raw_html)
    txt = html_lib.unescape(_TAG_RE.sub("", _BR_RE.sub("\n", re.sub(r"(?i)</p>|</div>|</li>|</h\d>", "\n", txt)))).strip()
    return re.sub(r"\n{3,}", "\n\n", txt)


def _extract_jd_from_html(page_html):
    """Extract job description text from JSON-LD JobPosting blocks (or main/article fallback)."""
    for m in _JSONLD_RE.finditer(page_html):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("@graph") and isinstance(node["@graph"], list):
                nodes.extend(node["@graph"])
                continue
            desc = node.get("description")
            if isinstance(desc, str) and len(desc) >= 120:
                txt = _clean_html_text(desc)
                if len(txt) >= 120:
                    return txt
    for tag in ("main", "article"):
        m = re.search(rf"(?is)<{tag}\b[^>]*>(.*?)</{tag}>", page_html)
        if m:
            txt = _clean_html_text(m.group(1))
            if len(txt) >= 250 and _JD_SECTION_RE.search(txt):
                return txt[:12000]
    return ""


def _enrich_from_comeet_embed(url, page_html, get_page):
    """If a custom/Webflow page embeds COMEET.init, fetch full position details from Comeet's public API."""
    m_uid = _COMEET_UID_RE.search(page_html)
    m_tok = _COMEET_TOKEN_RE.search(page_html)
    m_pos = _COMEET_POS_RE.search(url)
    if not (m_uid and m_tok and m_pos):
        return "", "", ""
    pos_uid = f"{m_pos.group(1).upper()}.{m_pos.group(2).upper()}"
    api_url = (f"https://www.comeet.co/careers-api/2.0/company/{m_uid.group(1)}"
               f"/positions/{pos_uid}?token={m_tok.group(1)}&details=true")
    try:
        data = json.loads(get_page(api_url))
    except Exception:
        return "", "", ""
    parts = []
    for sec in (data.get("details") or []):
        name = (sec.get("name") or "").strip()
        val = _clean_html_text(sec.get("value") or "")
        if val:
            parts.append((f"{name}\n{val}" if name else val).strip())
    jd = "\n\n".join(parts)
    loc_obj = data.get("location") or {}
    loc = loc_obj.get("city") or loc_obj.get("name") or ""
    addr = loc_obj.get("street_name") or ""
    if addr and jd:
        jd += f"\n\nOffice Address: {addr}" + (f", {loc}" if loc else "")
    mode = (data.get("workplace_type") or "").strip()
    return jd, loc, mode


def enrich_from_link(rec, page_fetcher=None):
    """If rec has a short teaser body and a direct job URL, fetch full JD from the link."""
    if len(rec.get("body") or "") >= 300 or not is_direct_job_url(rec.get("link", "")):
        return rec
    try:
        get_page = page_fetcher or fetch_html
        page_html = get_page(rec["link"])
        jd = _extract_jd_from_html(page_html)
        c_loc = c_mode = ""
        if not jd or not rec.get("mode") or rec["mode"] == "unknown":
            c_jd, c_loc, c_mode = _enrich_from_comeet_embed(rec["link"], page_html, get_page)
            if c_jd and len(c_jd) > len(jd):
                jd = c_jd
        if jd:
            rec["body"] = (rec["body"].rstrip() + "\n\n" + jd).strip()
            if not rec.get("location"):
                rec["location"] = c_loc or wa.extract_location(jd)
            if not rec.get("mode") or rec["mode"] == "unknown":
                rec["mode"] = c_mode or wa.extract_mode(jd)
    except Exception:
        pass
    return rec


def fetch_channel(channel, out_folder, days=14, since=None, max_pages=10, delay=1.5,
                  min_chars=60, keep_all=False, keywords=None, title_matchers=None,
                  enrich=False, today=None, fetcher=None, enrich_fetcher=None):
    refuse_inside_skill(out_folder)
    ch = normalize_channel(channel)
    if not ch or ch.startswith("+"):
        raise ValueError(f"Channel must be a public username (not an invite link): {channel}")

    cutoff = None
    if since:
        cutoff = datetime.date.fromisoformat(since)
    elif days and days > 0:
        ref = today or datetime.date.today()
        cutoff = ref - datetime.timedelta(days=days)

    kw_list = [k.strip().lower() for k in (keywords or []) if k.strip()]
    have = postings_io.known_ids(out_folder)
    get_page = fetcher or fetch_html

    stats = {"channel": ch, "pages": 0, "parsed": 0, "in_range": 0, "matched": 0, "saved": 0, "skipped_dup": 0}
    before_id = None
    seen_ids = set()

    for page_idx in range(max_pages):
        url = f"https://t.me/s/{ch}" + (f"?before={before_id}" if before_id else "")
        if page_idx > 0 and delay > 0:
            time.sleep(delay)
        page_html = get_page(url)
        msgs = parse_channel_page(page_html, default_channel=ch)
        stats["pages"] += 1
        if not msgs:
            break

        oldest_id = None
        oldest_date = None
        new_on_page = 0

        for m in msgs:
            mid = m["msg_id"]
            if mid in seen_ids:
                continue
            seen_ids.add(mid)
            new_on_page += 1
            stats["parsed"] += 1

            if oldest_id is None or mid < oldest_id:
                oldest_id = mid
            dt = m["date"]
            if dt and (oldest_date is None or dt < oldest_date):
                oldest_date = dt

            if cutoff and dt and dt < cutoff:
                continue
            stats["in_range"] += 1

            digest_items = m.get("digest_items") or []
            if digest_items:
                for idx, item in enumerate(digest_items, 1):
                    if kw_list and not any(k in item["body"].lower() for k in kw_list):
                        continue
                    if not keep_all and title_matchers and not any(p.search(item["title"]) for p in title_matchers):
                        continue
                    stats["matched"] += 1
                    jid = f"tg-{ch}-{mid}-{idx}"
                    if jid in have:
                        stats["skipped_dup"] += 1
                        continue
                    rec = {
                        "id": jid,
                        "title": item["title"],
                        "company": item["company"],
                        "location": item["location"],
                        "mode": item["mode"],
                        "posted": dt.isoformat() if dt else "",
                        "link": item["link"],
                        "source": f"telegram:{ch}",
                        "body": item["body"],
                    }
                    if enrich:
                        rec = enrich_from_link(rec, page_fetcher=enrich_fetcher)
                    postings_io.add(out_folder, rec)
                    have.add(jid)
                    stats["saved"] += 1
                continue

            body = m["body"]
            if not keep_all and not wa.is_job_posting(body, min_chars=min_chars):
                continue
            if kw_list and not any(k in body.lower() for k in kw_list):
                continue
            title = wa.extract_title(body)
            if not keep_all and title_matchers and not any(p.search(title) or p.search(body[:200]) for p in title_matchers):
                continue
            stats["matched"] += 1

            jid = f"tg-{ch}-{mid}"
            if jid in have:
                stats["skipped_dup"] += 1
                continue

            rec = {
                "id": jid,
                "title": title,
                "company": wa.extract_company(body) or f"Telegram ({ch})",
                "location": wa.extract_location(body),
                "mode": wa.extract_mode(body),
                "posted": dt.isoformat() if dt else "",
                "link": pick_link(m["links"], body, ch, mid),
                "source": f"telegram:{ch}",
                "body": body,
            }
            if enrich:
                rec = enrich_from_link(rec, page_fetcher=enrich_fetcher)
            postings_io.add(out_folder, rec)
            have.add(jid)
            stats["saved"] += 1

        if new_on_page == 0 or oldest_id is None:
            break
        if cutoff and oldest_date and oldest_date < cutoff:
            break
        before_id = oldest_id

    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", default="", help="Public Telegram channel username(s), comma-separated")
    ap.add_argument("--config", default="", help="Path to job-kit.config.md (reads telegram: list)")
    ap.add_argument("--out", required=True, help="Target postings folder (writes postings.jsonl)")
    ap.add_argument("--days", type=int, default=14, help="Keep posts from the last N days (0 = all; default 14)")
    ap.add_argument("--since", default="", help="Keep posts on or after YYYY-MM-DD (overrides --days)")
    ap.add_argument("--max-pages", type=int, default=10, help="Max preview pages per channel (default 10)")
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between page fetches (default 1.5)")
    ap.add_argument("--min-chars", type=int, default=60, help="Minimum post length without job URL (default 60)")
    ap.add_argument("--keywords", default="", help="Optional comma-separated keywords (post must match at least one)")
    ap.add_argument("--all", dest="keep_all", action="store_true", help="Skip job-signal filter")
    ap.add_argument("--no-enrich", action="store_true", help="Do not follow direct job links to fetch full JD for short teasers")
    a = ap.parse_args()

    channels = []
    if a.channel:
        channels.extend(normalize_channel(c) for c in a.channel.split(",") if c.strip())
    if a.config:
        channels.extend(load_channels_from_config(a.config))
    channels = list(dict.fromkeys(c for c in channels if c))
    if not channels:
        ap.error("Provide --channel or a --config with a telegram: list")

    kw = [k.strip() for k in a.keywords.split(",") if k.strip()] if a.keywords else None
    title_matchers = None
    if a.config and not kw and not a.keep_all:
        import fetch_careers as fc
        jobs_folder = os.path.dirname(os.path.abspath(a.config))
        gkw = [k.lower() for k in fc.config_value(a.config, "careers_keywords")]
        if gkw:
            title_matchers = [fc._term_pattern(k, jobs_folder) for k in gkw]
        else:
            title_matchers = fc.derive_title_matchers(
                fc.config_value(a.config, "target_titles"),
                fc.config_value(a.config, "extra_keywords"),
                jobs_folder,
            ) or None
    total_saved = 0
    for ch in channels:
        try:
            st = fetch_channel(
                ch,
                a.out,
                days=a.days,
                since=a.since or None,
                max_pages=a.max_pages,
                delay=a.delay,
                min_chars=a.min_chars,
                keep_all=a.keep_all,
                keywords=kw,
                title_matchers=title_matchers,
                enrich=not a.no_enrich,
            )
            total_saved += st["saved"]
            print(
                f"[telegram:{st['channel']}] pages={st['pages']} parsed={st['parsed']} "
                f"in_range={st['in_range']} matched={st['matched']} saved={st['saved']} skipped_dup={st['skipped_dup']}"
            )
        except Exception as e:
            print(f"[telegram:{ch}] error: {e}", file=sys.stderr)
    print(f"total saved={total_saved}")


if __name__ == "__main__":
    main()
