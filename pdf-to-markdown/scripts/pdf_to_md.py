#!/usr/bin/env python3
"""
Convert PDF files (including multi-column academic papers, tables, and slides)
into clean, structured Markdown (.md), with automated Pre-Conversion (PDF)
and Post-Conversion (Markdown) auditing.
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Adobe Private Use Area old-style numerals & symbols (common in ACM/IEEE LaTeX PDFs)
PUA_DIGIT_MAP = {
    **{chr(0xF643 + i): str(i) for i in range(10)},
    "\uf642": "%",
    "\uf653": "$",
    "\uf0e8": "→",
    "\uf8f1": "⎧",
    "\uf8f2": "⎨",
    "\uf8f3": "⎩",
    "\uf8f4": "⎪",
}
LIGATURE_MAP = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


@dataclass
class PreAuditReport:
    pdf_path: str
    total_pages: int
    selected_pages: list[int]
    title: str
    author: str
    toc_entries: int
    raw_word_count: int
    raw_char_count: int
    image_count: int
    detected_tables: int
    pua_chars_detected: int
    empty_or_scanned_pages: list[int] = field(default_factory=list)


@dataclass
class PostAuditReport:
    md_path: str
    md_word_count: int
    md_char_count: int
    word_retention_ratio: float
    heading_count: int
    headings_preview: list[str]
    md_table_rows: int
    remaining_pua_or_replacement_chars: int
    warnings: list[str] = field(default_factory=list)


def count_pua_or_replacement(text: str) -> int:
    return sum(1 for c in text if (0xE000 <= ord(c) <= 0xF8FF) or c == "\ufffd")


def promote_academic_headings(text: str) -> str:
    """
    Promote standalone bold academic section headings (e.g. '**1.** **INTRODUCTION**',
    '**2.1.1 Topology**', '**Abstract**') to proper Markdown headings (##, ###, ####).
    """
    out_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        # Merge adjacent bold spans on a standalone line, e.g. "**1.** **INTRODUCTION**" -> "**1. INTRODUCTION**"
        if stripped.startswith("**") and stripped.endswith("**") and len(stripped) < 120:
            inner = re.sub(r"\*\*\s+\*\*", " ", stripped[2:-2]).strip()
            # Ensure no internal unmerged '**' remains (which would mean bold+normal text on the same line)
            if "**" not in inner:
                # 1. Named top-level sections (Abstract, References, Acknowledgments, Appendix)
                if re.match(
                    r"^(?:abstract|references|acknowledgm?ents|appendix|categories and subject descriptors|general terms|keywords)$",
                    inner,
                    flags=re.IGNORECASE,
                ):
                    out_lines.append(f"## {inner}")
                    continue
                # 2. Sub-subsection: e.g. "2.1.1 Topology"
                if re.match(r"^\d+\.\d+\.\d+\.?\s+\S+", inner):
                    out_lines.append(f"#### {inner}")
                    continue
                # 3. Subsection: e.g. "2.1 Current Data Center Network Topologies"
                if re.match(r"^\d+\.\d+\.?\s+\S+", inner):
                    out_lines.append(f"### {inner}")
                    continue
                # 4. Top-level numbered section: e.g. "1. INTRODUCTION" or "1 Introduction"
                if re.match(r"^(?:[1-9]\d?|[IVX]+)\.?\s+[A-Z][A-Za-z0-9\s,\-:&/()]+$", inner):
                    out_lines.append(f"## {inner}")
                    continue
        out_lines.append(line)
    return "\n".join(out_lines)


def clean_diagram_pseudo_tables(text: str) -> str:
    """
    Replace bogus '|Col1|Col2|...' tables (generated when vector diagram gridlines
    are mistaken for tables) with deduplicated cell text, or remove if empty.
    """
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].strip()
        if re.match(r"^\|Col1\|", line):
            table_lines = [lines[i]]
            i += 1
            while i < n and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            # Extract unique non-empty cell contents from body rows (skip header & separator)
            unique_cells: list[str] = []
            for row in table_lines[2:]:
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                for cell in cells:
                    if not cell or re.fullmatch(r"[-:\s]+", cell):
                        continue
                    cleaned_cell = cell.replace("<br>", "\n").strip()
                    if cleaned_cell and cleaned_cell not in unique_cells:
                        unique_cells.append(cleaned_cell)
            if unique_cells:
                out.append("\n\n".join(unique_cells))
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)


def clean_markdown_text(text: str) -> str:
    """Clean PUA digits, ligatures, vector-font garbage, academic headings, and blank lines."""
    for src, dst in PUA_DIGIT_MAP.items():
        text = text.replace(src, dst)
    for src, dst in LIGATURE_MAP.items():
        text = text.replace(src, dst)

    # Fix missing space after converted old-style numerals when immediately followed by letters
    text = re.sub(r"(\b(?:VL|layer-|tier-)\d)([a-z]{3,})", r"\1 \2", text)

    # Drop lines consisting strictly of unmapped vector-figure replacement characters (\ufffd) and whitespace
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        if line.strip() and re.fullmatch(r"[\ufffd\s|*\-_]+", line.strip()) and "\ufffd" in line:
            continue
        # Clean bracketed replacement glyphs from TeX math delimiters, e.g. "[]" -> ""
        line = re.sub(r"\[\s*\ufffd\s*\]", "", line)
        line = line.replace("\ufffd", "")
        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)
    text = clean_diagram_pseudo_tables(text)
    text = promote_academic_headings(text)

    # Collapse 3+ consecutive newlines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def parse_pages(pages_str: str) -> list[int]:
    """Parse 1-based page specification (e.g. '1-3,5') into 0-based page indices."""
    pages: set[int] = set()
    for part in pages_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = int(start_s), int(end_s)
            for p in range(start, end + 1):
                if p >= 1:
                    pages.add(p - 1)
        else:
            p = int(part)
            if p >= 1:
                pages.add(p - 1)
    return sorted(pages)


def run_pre_audit(pdf_path: Path, pages: list[int] | None = None) -> PreAuditReport:
    """Inspect the PDF before conversion to establish baseline metrics."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    total_pages = len(doc)
    target_pages = pages if pages is not None else list(range(total_pages))
    target_pages = [p for p in target_pages if 0 <= p < total_pages]

    meta = doc.metadata or {}
    toc = doc.get_toc() or []

    raw_words = 0
    raw_chars = 0
    images = 0
    tables = 0
    pua_count = 0
    empty_pages: list[int] = []

    for pno in target_pages:
        page = doc[pno]
        txt = page.get_text("text") or ""
        words = txt.split()
        raw_words += len(words)
        raw_chars += len(txt)
        pua_count += count_pua_or_replacement(txt)
        page_imgs = len(page.get_images(full=True))
        images += page_imgs
        try:
            tabs = page.find_tables()
            tables += len(tabs.tables) if tabs and hasattr(tabs, "tables") else 0
        except Exception:
            pass
        if len(words) < 10:
            empty_pages.append(pno + 1)

    doc.close()
    return PreAuditReport(
        pdf_path=str(pdf_path),
        total_pages=total_pages,
        selected_pages=[p + 1 for p in target_pages],
        title=meta.get("title", "") or "",
        author=meta.get("author", "") or "",
        toc_entries=len(toc),
        raw_word_count=raw_words,
        raw_char_count=raw_chars,
        image_count=images,
        detected_tables=tables,
        pua_chars_detected=pua_count,
        empty_or_scanned_pages=empty_pages,
    )


def run_post_audit(md_path: Path, md_content: str, pre: PreAuditReport) -> PostAuditReport:
    """Verify the generated Markdown against the Pre-Conversion PDF baseline."""
    words = md_content.split()
    md_word_count = len(words)
    md_char_count = len(md_content)
    ratio = round(md_word_count / pre.raw_word_count, 3) if pre.raw_word_count > 0 else 1.0

    headings = re.findall(r"^(#{1,6}\s+.+)$", md_content, flags=re.MULTILINE)
    table_rows = len(re.findall(r"^\|.+\|$", md_content, flags=re.MULTILINE))
    remaining_pua = count_pua_or_replacement(md_content)

    warnings: list[str] = []
    if pre.empty_or_scanned_pages:
        warnings.append(
            f"Pages with very little selectable text (possible scan/figure-only): {pre.empty_or_scanned_pages}"
        )
    if ratio < 0.85:
        warnings.append(
            f"Low word retention ratio ({ratio:.1%}); check for dropped text blocks or complex figures."
        )
    if remaining_pua > 0:
        warnings.append(
            f"{remaining_pua} unmapped PUA/replacement character(s) remain in the Markdown output."
        )
    if len(headings) == 0:
        warnings.append("No Markdown headings (#) were detected in output.")

    return PostAuditReport(
        md_path=str(md_path),
        md_word_count=md_word_count,
        md_char_count=md_char_count,
        word_retention_ratio=ratio,
        heading_count=len(headings),
        headings_preview=[h.strip() for h in headings[:15]],
        md_table_rows=table_rows,
        remaining_pua_or_replacement_chars=remaining_pua,
        warnings=warnings,
    )


def print_audit_summary(pre: PreAuditReport, post: PostAuditReport) -> None:
    print("\n" + "=" * 65)
    print(f"AUDIT REPORT: {Path(pre.pdf_path).name}")
    print("=" * 65)
    print("[1] PRE-CONVERSION AUDIT (PDF Source)")
    print(f"    - Pages converted : {len(pre.selected_pages)} / {pre.total_pages}")
    if pre.title or pre.author:
        print(f"    - Metadata        : Title='{pre.title}' | Author='{pre.author}'")
    print(f"    - Raw words/chars : {pre.raw_word_count:,} words ({pre.raw_char_count:,} chars)")
    print(f"    - Embedded assets : {pre.image_count} images, {pre.detected_tables} detected tables, {pre.toc_entries} TOC entries")
    print(f"    - PUA glyphs found: {pre.pua_chars_detected} (auto-normalized during conversion)")

    print("\n[2] POST-CONVERSION AUDIT (Generated Markdown)")
    print(f"    - Output file     : {post.md_path}")
    print(f"    - MD words/chars  : {post.md_word_count:,} words ({post.md_char_count:,} chars)")
    print(f"    - Word retention  : {post.word_retention_ratio:.1%}")
    print(f"    - Structure       : {post.heading_count} headings, {post.md_table_rows} table rows")
    print(f"    - Remaining PUA   : {post.remaining_pua_or_replacement_chars}")
    if post.headings_preview:
        print("    - Headings sample :")
        for h in post.headings_preview[:8]:
            print(f"        {h}")
    if post.warnings:
        print("\n[!] AUDIT WARNINGS:")
        for w in post.warnings:
            print(f"    * {w}")
    else:
        print("\n[OK] AUDIT PASSED: High fidelity conversion with no warnings.")
    print("=" * 65 + "\n")


def convert_pdf_to_md(
    pdf_path: Path,
    output_path: Path | None = None,
    pages: list[int] | None = None,
    extract_images: bool = False,
    page_separators: bool = False,
    quiet_audit: bool = False,
) -> tuple[Path, PreAuditReport, PostAuditReport]:
    """Convert a single PDF file to Markdown with Pre & Post Auditing."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if output_path is None:
        output_path = pdf_path.with_suffix(".md")
    elif output_path.is_dir():
        output_path = output_path / f"{pdf_path.stem}.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Pre-conversion audit
    pre_report = run_pre_audit(pdf_path, pages)

    # 2. Conversion
    import pymupdf4llm

    kwargs: dict = {}
    if pages is not None:
        kwargs["pages"] = pages

    if extract_images:
        img_dir = output_path.parent / f"{output_path.stem}_images"
        img_dir.mkdir(parents=True, exist_ok=True)
        kwargs["write_images"] = True
        kwargs["image_path"] = str(img_dir)

    if page_separators:
        kwargs["page_chunks"] = True
        chunks = pymupdf4llm.to_markdown(str(pdf_path), **kwargs)
        parts = []
        for idx, chunk in enumerate(chunks):
            page_num = chunk.get("metadata", {}).get("page", idx + 1)
            page_text = clean_markdown_text(chunk.get("text", ""))
            parts.append(f"<!-- Page {page_num} -->\n\n{page_text}")
        md_content = "\n\n---\n\n".join(parts) + "\n"
    else:
        raw_md = pymupdf4llm.to_markdown(str(pdf_path), **kwargs)
        md_content = clean_markdown_text(raw_md)

    output_path.write_text(md_content, encoding="utf-8")

    # 3. Post-conversion audit
    post_report = run_post_audit(output_path, md_content, pre_report)
    if not quiet_audit:
        print_audit_summary(pre_report, post_report)

    return output_path, pre_report, post_report


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Convert PDF file(s) to structured Markdown (.md) with Pre/Post Auditing."
    )
    parser.add_argument(
        "input",
        nargs="+",
        help="Path(s) to PDF file(s) or directory containing PDFs.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output .md file path (for single PDF) or output directory.",
    )
    parser.add_argument(
        "--pages",
        help="1-based pages to convert, e.g. '1-5' or '1,3,7-10'. Default: all pages.",
    )
    parser.add_argument(
        "--images",
        action="store_true",
        help="Extract embedded images into a '<stem>_images/' subfolder.",
    )
    parser.add_argument(
        "--page-separators",
        action="store_true",
        help="Insert '<!-- Page N -->' and '---' dividers between pages.",
    )
    parser.add_argument(
        "--audit-json",
        help="Optional path to save the full Pre/Post Audit Report as JSON.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress detailed console audit table.",
    )

    args = parser.parse_args()
    pages = parse_pages(args.pages) if args.pages else None
    out_arg = Path(args.output) if args.output else None

    pdf_files: list[Path] = []
    for item in args.input:
        p = Path(item)
        if p.is_dir():
            pdf_files.extend(sorted(p.glob("*.pdf")))
        else:
            pdf_files.append(p)

    if not pdf_files:
        print("No PDF files found to convert.", file=sys.stderr)
        sys.exit(1)

    all_audits = []
    for pdf_file in pdf_files:
        if out_arg and len(pdf_files) > 1:
            out_arg.mkdir(parents=True, exist_ok=True)
            target = out_arg / f"{pdf_file.stem}.md"
        else:
            target = out_arg

        saved, pre, post = convert_pdf_to_md(
            pdf_path=pdf_file,
            output_path=target,
            pages=pages,
            extract_images=args.images,
            page_separators=args.page_separators,
            quiet_audit=args.quiet,
        )
        all_audits.append({"pre_audit": asdict(pre), "post_audit": asdict(post)})

    if args.audit_json:
        Path(args.audit_json).write_text(
            json.dumps(all_audits, indent=2, ensure_ascii=False), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
