#!/usr/bin/env python3
"""Render a resume or cover letter HTML to PDF and run verification checks.

Uses headless Edge/Chrome (or Playwright if installed), then verifies page count,
placeholders ([N], TODO), banned phrases (built-in + config), and optional
poppler-utils checks (pdfinfo, pdftotext, pdffonts, pdftoppm).

Usage:
    python render_and_check.py --html Resume.html [--out Resume.pdf]
        [--config job-kit.config.md] [--page-limit 1] [--png] [--check-only]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

DEFAULT_BANNED = [
    "passionate",
    "results-driven",
    "spearheaded",
    "proven track record",
    "thrilled",
    "excited to",
    "i am writing to apply",
    "from design to production",
    "owns end to end",
]

PLACEHOLDER_RE = re.compile(r"\[N\]|\bTODO\b|\bTBD\b|PLACEHOLDER", re.I)

BROWSER_CANDIDATES = [
    "msedge",
    "msedge.exe",
    "chrome",
    "chrome.exe",
    "google-chrome",
    "chromium",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def refuse_inside_skill(path):
    skill = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = os.path.realpath(path)
    if (p == skill or p.startswith(skill + os.sep)) and not p.startswith(os.path.join(skill, "private") + os.sep):
        sys.exit(f"refusing to write inside the skill folder ({p}); use your jobs folder or a 'private/' folder")


def parse_banned_from_config(config_path):
    if not config_path or not os.path.isfile(config_path):
        return [], None
    text = open(config_path, encoding="utf-8", errors="replace").read()
    banned, page_limit, in_banned = [], None, False
    for raw in text.splitlines():
        line = raw.split("  #")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key, val = m.group(1), m.group(2).strip().strip("\"'")
            in_banned = key == "banned_phrases"
            if key == "page_limit" and val.isdigit():
                page_limit = int(val)
        elif in_banned and line.lstrip().startswith("- "):
            banned.append(line.lstrip()[2:].strip().strip("\"'"))
    return banned, page_limit


def find_browser(explicit=None):
    if explicit:
        return explicit if os.path.isfile(explicit) or shutil.which(explicit) else None
    for cand in BROWSER_CANDIDATES:
        found = shutil.which(cand) if not os.path.isabs(cand) else (cand if os.path.isfile(cand) else None)
        if found:
            return found
    return None


def render_pdf(html_path, pdf_path, browser):
    html_abs = os.path.abspath(html_path)
    pdf_abs = os.path.abspath(pdf_path)
    os.makedirs(os.path.dirname(pdf_abs) or ".", exist_ok=True)
    uri = "file:///" + html_abs.replace("\\", "/")
    cmd = [
        browser,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_abs}",
        uri,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not os.path.isfile(pdf_abs):
        raise RuntimeError(f"browser render failed (rc={res.returncode}): {res.stderr.strip()}")


def count_pdf_pages_fallback(pdf_path):
    """Best-effort page count from raw PDF bytes when poppler pdfinfo is unavailable."""
    data = open(pdf_path, "rb").read()
    # Count /Type /Page (not /Pages)
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


def run_tool(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return None, "", ""


def html_plain_text(html_path):
    raw = open(html_path, encoding="utf-8", errors="replace").read()
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", raw).strip()


def check_text_content(txt, banned_phrases):
    issues = []
    for m in PLACEHOLDER_RE.finditer(txt):
        issues.append(f"placeholder found in text: {m.group(0)!r}")
    low = txt.lower()
    for phrase in banned_phrases:
        if phrase.lower() in low:
            issues.append(f"banned phrase found: {phrase!r}")
    return issues


def check_pdf(pdf_path, page_limit, banned_phrases, make_png=False, html_path=None):
    issues = []
    info = {"pdf": pdf_path, "size_bytes": os.path.getsize(pdf_path)}

    # 1. Page count & size
    rc, out, _ = run_tool(["pdfinfo", pdf_path])
    pages = None
    if rc == 0:
        for line in out.splitlines():
            if line.startswith("Pages:"):
                pages = int(line.split(":", 1)[1].strip())
            elif line.startswith("Page size:"):
                info["page_size"] = line.split(":", 1)[1].strip()
    else:
        pages = count_pdf_pages_fallback(pdf_path)
        info["page_count_source"] = "python-fallback"
    info["pages"] = pages
    if pages is not None and page_limit and pages > page_limit:
        issues.append(f"page count {pages} exceeds limit {page_limit}")
    if pages == 0:
        issues.append("PDF has 0 pages")

    # 2. Text extraction & content checks
    rc, txt, _ = run_tool(["pdftotext", "-layout", pdf_path, "-"])
    if rc == 0:
        info["text_chars"] = len(txt.strip())
        if not txt.strip():
            issues.append("no extractable text layer in PDF")
        issues.extend(check_text_content(txt, banned_phrases))
    else:
        info["pdftotext"] = "not installed (checked HTML source instead)" if html_path else "not installed (skipped text-layer checks)"
        if html_path and os.path.isfile(html_path):
            issues.extend(check_text_content(html_plain_text(html_path), banned_phrases))

    # 3. Fonts
    rc, fout, _ = run_tool(["pdffonts", pdf_path])
    if rc == 0:
        info["fonts_lines"] = max(0, len(fout.strip().splitlines()) - 2)

    # 4. PNG render
    if make_png:
        prefix = os.path.splitext(pdf_path)[0] + "-page"
        rc, _, err = run_tool(["pdftoppm", "-r", "100", "-png", pdf_path, prefix])
        if rc == 0:
            info["png_prefix"] = prefix
        else:
            info["png"] = f"pdftoppm not available ({err.strip()})"

    return issues, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="input HTML file to render")
    ap.add_argument("--out", help="output PDF path (default: <html_stem>.pdf)")
    ap.add_argument("--config", help="job-kit.config.md for banned_phrases and page_limit")
    ap.add_argument("--page-limit", type=int, help="override page limit (default: from config or 1)")
    ap.add_argument("--browser", help="path to Edge/Chrome executable")
    ap.add_argument("--png", action="store_true", help="also render PNG via pdftoppm if available")
    ap.add_argument("--check-only", action="store_true", help="skip rendering; check existing --out PDF")
    a = ap.parse_args()

    if not a.check_only and not a.html:
        ap.error("--html is required unless --check-only is set")
    pdf_path = a.out or (os.path.splitext(a.html)[0] + ".pdf")
    refuse_inside_skill(pdf_path)

    cfg_banned, cfg_limit = parse_banned_from_config(a.config)
    page_limit = a.page_limit if a.page_limit is not None else (cfg_limit or 1)
    banned = list(dict.fromkeys(DEFAULT_BANNED + cfg_banned))

    if not a.check_only:
        browser = find_browser(a.browser)
        if not browser:
            sys.exit("no headless Chromium browser found (pass --browser)")
        render_pdf(a.html, pdf_path, browser)

    if not os.path.isfile(pdf_path):
        sys.exit(f"PDF not found: {pdf_path}")

    issues, info = check_pdf(pdf_path, page_limit, banned, make_png=a.png, html_path=a.html)
    print(f"PDF: {info['pdf']} ({info['size_bytes']} bytes, {info.get('pages', '?')} page(s))")
    for k in ("page_size", "text_chars", "fonts_lines", "pdftotext", "png_prefix", "png"):
        if k in info:
            print(f"  {k}: {info[k]}")
    if issues:
        print("ISSUES:")
        for i in issues:
            print(f"  - {i}")
        return 1
    print("OK: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
