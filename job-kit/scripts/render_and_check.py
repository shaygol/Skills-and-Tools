#!/usr/bin/env python3
"""Render a resume or cover letter HTML to PDF and run verification checks.

Uses headless Edge/Chrome (or Playwright if installed), then verifies page count,
placeholders ([N], TODO), banned phrases (built-in + config), raw PDF text-stream
reading order, and page/font/PNG checks via poppler-utils (pdfinfo, pdftotext,
pdffonts, pdftoppm) with an automatic PyMuPDF (pymupdf / fitz) fallback on Windows
or systems without Poppler. It also warns, without failing, on a lone short last line
of a bullet and on a default (random-suffix) LinkedIn URL.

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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import parse_config, refuse_inside_skill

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

SECTION_HEADINGS = {
    "summary",
    "professional experience",
    "experience",
    "work experience",
    "skills",
    "technical skills",
    "core skills",
    "education",
    "military service",
    "projects",
    "selected projects",
}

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


def _load_pymupdf():
    for mod_name in ("pymupdf", "fitz"):
        try:
            return __import__(mod_name)
        except ImportError:
            continue
    return None


def parse_banned_from_config(config_path):
    if not config_path or not os.path.isfile(config_path):
        return [], None
    cfg = parse_config(open(config_path, encoding="utf-8", errors="replace").read())
    banned = [str(x) for x in (cfg.get("banned_phrases") or [])]
    lim = cfg.get("page_limit")
    return banned, (int(lim) if str(lim).isdigit() else None)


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
    """Best-effort page count from raw PDF bytes when poppler and PyMuPDF are unavailable."""
    data = open(pdf_path, "rb").read()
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


END_PUNCT_RE = re.compile(r"[.!?][\"')\]]*$")
LINKEDIN_RE = re.compile(r"linkedin\.com/in/([A-Za-z0-9_%-]+)", re.I)
# LinkedIn's default profile slug ends in "-" plus a run of hex characters with at least one digit.
DEFAULT_SLUG_RE = re.compile(r"-(?=[0-9a-f]*\d)[0-9a-f]{6,}$", re.I)


def check_polish(layout_txt):
    """Return warnings for visual slips a reader notices but that do not break the page.

    - A lone short last line: a line of one or two words that ends a sentence, right after a
      line that is long (40+ characters and most of the page width) and has no end
      punctuation, so it is a wrap, not a heading or a short item.
    - A default LinkedIn URL (slug ending in random hex) instead of the custom one.
    """
    warnings = []
    lines = [ln.strip() for ln in (layout_txt or "").splitlines()]
    widest = max((len(ln) for ln in lines), default=0)
    for prev, cur in zip(lines, lines[1:]):
        if not prev or not cur or len(cur.split()) > 2:
            continue
        is_wrap = len(prev) >= max(40, 0.6 * widest)
        if is_wrap and END_PUNCT_RE.search(cur) and not END_PUNCT_RE.search(prev):
            warnings.append(f"lone short last line: {cur!r} (after {prev[-40:]!r})")
    for m in LINKEDIN_RE.finditer(layout_txt or ""):
        if DEFAULT_SLUG_RE.search(m.group(1)):
            warnings.append(f"default LinkedIn URL slug: {m.group(0)!r} (set a custom URL in the profile)")
    return warnings


def check_stream_order(layout_txt, raw_txt):
    """Verify raw PDF text stream order matches visual top-to-bottom layout order.

    Catches Chromium/Skia stacking bugs (e.g. CSS position:relative on <header> or <li>
    causing the candidate header or bullets to emit at the end of the raw PDF stream).
    """
    issues = []
    layout_lines = [ln.strip() for ln in (layout_txt or "").splitlines() if ln.strip()]
    raw_lines = [ln.strip() for ln in (raw_txt or "").splitlines() if ln.strip()]
    if not layout_lines or not raw_lines:
        return issues

    top_header = layout_lines[0]
    raw_idx = next((i for i, ln in enumerate(raw_lines) if top_header in ln), None)
    if raw_idx is not None and raw_idx > 0:
        preceding_headings = [ln for ln in raw_lines[:raw_idx] if ln.lower().rstrip(":") in SECTION_HEADINGS]
        if preceding_headings:
            issues.append(
                f"PDF raw text stream is out of visual order: top header {top_header!r} "
                f"appears after section(s) {preceding_headings[:2]} (check CSS position:relative/absolute)"
            )

    # Check if a section that has content in visual order is immediately followed by the next
    # section heading in raw stream order (symptom of bullets detached to end of stream).
    def _heading_positions(lines):
        pos = []
        for idx, ln in enumerate(lines):
            key = ln.lower().rstrip(":")
            if key in SECTION_HEADINGS:
                pos.append((key, idx))
        return pos

    l_pos = _heading_positions(layout_lines)
    r_map = {}
    for key, idx in _heading_positions(raw_lines):
        r_map.setdefault(key, idx)

    detached = []
    for i in range(len(l_pos) - 1):
        sec, l_start = l_pos[i]
        next_sec, l_end = l_pos[i + 1]
        if l_end - l_start >= 3 and sec in r_map and next_sec in r_map:
            if r_map[next_sec] - r_map[sec] == 1:
                detached.append(sec)
    if detached:
        issues.append(
            f"PDF raw text stream detaches body/bullet content from section(s) {detached} "
            "(check CSS position:relative/absolute on list items)"
        )
    return issues


def check_pdf(pdf_path, page_limit, banned_phrases, make_png=False, html_path=None):
    issues = []
    info = {"pdf": pdf_path, "size_bytes": os.path.getsize(pdf_path)}
    fitz_mod = None
    fitz_doc = None
    fitz_failed = False

    def get_fitz_doc():
        nonlocal fitz_mod, fitz_doc, fitz_failed
        if fitz_doc is not None or fitz_failed:
            return fitz_doc
        fitz_mod = _load_pymupdf()
        if fitz_mod is not None:
            try:
                fitz_doc = fitz_mod.open(pdf_path)
            except Exception:
                fitz_failed = True
                return None
        return fitz_doc

    try:
        # 1. Page count & size
        rc, out, _ = run_tool(["pdfinfo", pdf_path])
        pages = None
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Pages:"):
                    pages = int(line.split(":", 1)[1].strip())
                elif line.startswith("Page size:"):
                    info["page_size"] = line.split(":", 1)[1].strip()
        elif get_fitz_doc() is not None:
            doc = get_fitz_doc()
            pages = len(doc)
            if pages > 0:
                r = doc[0].rect
                info["page_size"] = f"{r.width:.1f} x {r.height:.1f} pts (pymupdf)"
        else:
            pages = count_pdf_pages_fallback(pdf_path)
            info["page_count_source"] = "python-fallback"
        info["pages"] = pages
        if pages is not None and page_limit and pages > page_limit:
            issues.append(f"page count {pages} exceeds limit {page_limit}")
        if pages == 0:
            issues.append("PDF has 0 pages")

        # 2. Text extraction, content checks & stream-order check
        rc, layout_txt, _ = run_tool(["pdftotext", "-layout", pdf_path, "-"])
        if rc == 0:
            _, raw_txt, _ = run_tool(["pdftotext", "-raw", pdf_path, "-"])
            info["text_chars"] = len(layout_txt.strip())
            if not layout_txt.strip():
                issues.append("no extractable text layer in PDF")
            issues.extend(check_text_content(layout_txt, banned_phrases))
            info["warnings"] = check_polish(layout_txt)
            if raw_txt:
                issues.extend(check_stream_order(layout_txt, raw_txt))
        elif get_fitz_doc() is not None:
            doc = get_fitz_doc()
            layout_txt = "\n".join(p.get_text("text", sort=True) for p in doc)
            raw_txt = "\n".join(p.get_text("text", sort=False) for p in doc)
            info["text_chars"] = len(layout_txt.strip())
            info["text_source"] = "pymupdf"
            if not layout_txt.strip():
                issues.append("no extractable text layer in PDF")
            issues.extend(check_text_content(layout_txt, banned_phrases))
            info["warnings"] = check_polish(layout_txt)
            issues.extend(check_stream_order(layout_txt, raw_txt))
        else:
            info["pdftotext"] = (
                "not installed (checked HTML source instead)"
                if html_path
                else "not installed (skipped text-layer checks)"
            )
            if html_path and os.path.isfile(html_path):
                plain = html_plain_text(html_path)
                issues.extend(check_text_content(plain, banned_phrases))
                # Line breaks are lost in plain HTML text, so only the LinkedIn check applies here.
                info["warnings"] = check_polish(plain)

        # 3. Fonts
        rc, fout, _ = run_tool(["pdffonts", pdf_path])
        if rc == 0:
            info["fonts_lines"] = max(0, len(fout.strip().splitlines()) - 2)
        elif get_fitz_doc() is not None:
            doc = get_fitz_doc()
            info["fonts_lines"] = len({f[3] for p in doc for f in p.get_fonts(full=True)})

        # 4. PNG render
        if make_png:
            prefix = os.path.splitext(pdf_path)[0] + "-page"
            rc, _, err = run_tool(["pdftoppm", "-r", "100", "-png", pdf_path, prefix])
            if rc == 0:
                info["png_prefix"] = prefix
            elif get_fitz_doc() is not None:
                doc = get_fitz_doc()
                for idx, page in enumerate(doc, 1):
                    page.get_pixmap(dpi=100).save(f"{prefix}-{idx}.png")
                info["png_prefix"] = prefix
            else:
                info["png"] = f"pdftoppm/pymupdf not available ({err.strip()})"
    finally:
        if fitz_doc is not None:
            fitz_doc.close()

    return issues, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="input HTML file to render")
    ap.add_argument("--out", help="output PDF path (default: <html_stem>.pdf)")
    ap.add_argument("--config", help="job-kit.config.md for banned_phrases and page_limit")
    ap.add_argument("--page-limit", type=int, help="override page limit (default: from config or 1)")
    ap.add_argument("--browser", help="path to Edge/Chrome executable")
    ap.add_argument("--png", action="store_true", help="also render PNG via pdftoppm or pymupdf")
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
    for k in ("page_size", "text_chars", "text_source", "fonts_lines", "pdftotext", "png_prefix", "png"):
        if k in info:
            print(f"  {k}: {info[k]}")
    if info.get("warnings"):
        print("WARNINGS (do not fail the check; fix where it costs no content):")
        for w in info["warnings"]:
            print(f"  - {w}")
    if issues:
        print("ISSUES:")
        for i in issues:
            print(f"  - {i}")
        return 1
    print("OK: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
