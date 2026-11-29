---
name: pdf-to-markdown
description: >-
  Convert PDF documents (academic papers, lecture slides, assignments, reports)
  into clean, structured Markdown (.md) files with mandatory Pre-Conversion (PDF)
  and Post-Conversion (Markdown) auditing. Preserves headings, multi-column
  reading order, tables, bold/italic formatting, and optional embedded images
  (similar to iLovePDF PDF-to-Markdown). Use this skill whenever the user asks
  to convert a PDF to Markdown/MD, extract a PDF into .md format, or batch-convert
  a directory of PDFs.
---

# PDF to Markdown (`pdf-to-markdown`)

Converts PDF files into clean, structured GitHub-Flavored Markdown (`.md`) using `pymupdf4llm`, with a mandatory **3-Phase Audit Workflow (Pre-Audit -> Convert -> Post-Audit & Fix)**.

---

## Mandatory 3-Phase Audit Workflow

Whenever converting a PDF to Markdown, you MUST follow all three phases:

### Phase 1: Pre-Conversion Audit Read (Before Generating `.md`)
1. **Inspect the PDF visually/textually before conversion**:
   - Read (with your file-reading tool) key pages of the source `.pdf` (e.g., page 1 and a representative middle/end page) to understand:
     - Layout structure (single-column vs. two-column academic paper vs. slide deck).
     - Mathematical equations, special notation, tables, and diagrams.
     - Section hierarchy and numbering scheme.
2. **Baseline Metrics (Automated in Script)**:
   - [pdf_to_md.py](./scripts/pdf_to_md.py) automatically runs `run_pre_audit()` on the PDF before converting, recording total pages, raw word/character counts, embedded images, detected tables, TOC entries, scanned/image-only pages, and Private Use Area (PUA) glyphs.

### Phase 2: Conversion
Run [pdf_to_md.py](./scripts/pdf_to_md.py). `<skill folder>` is the folder this `SKILL.md` is in. It needs `pymupdf4llm` (`pip install pymupdf4llm`).

```powershell
# Single PDF (creates <filename>.md next to the PDF and prints Pre/Post Audit Report)
python "<skill folder>/scripts/pdf_to_md.py" "path/to/document.pdf" -o "path/to/output.md"

# Specific pages (1-based)
python "<skill folder>/scripts/pdf_to_md.py" "path/to/document.pdf" --pages "1-5" -o "path/to/output.md"

# With extracted images and page dividers
python "<skill folder>/scripts/pdf_to_md.py" "path/to/document.pdf" --images --page-separators
```

### Phase 3: Post-Conversion Audit Read & Reconciliation (After Generating `.md`)
1. **Check the Automated Post-Audit Report**:
   - Review the script's `[2] POST-CONVERSION AUDIT` output:
     - **Word retention ratio** (should typically be `>= 90%`; investigate if `< 85%`).
     - **Remaining PUA / replacement characters** (must be `0`).
     - **Extracted headings & table rows** vs. the PDF baseline.
2. **Audit Read of the Generated `.md` File**:
   - Read the generated `.md` file and compare it against your Phase 1 PDF reading.
   - Verify and fix with your file-editing tool if needed:
     - Heading levels (`#`, `##`, `###`) match the paper's actual section hierarchy.
     - Multi-column reading order did not interleave paragraphs or figure captions mid-sentence.
     - Equations/formulas are cleanly formatted in LaTeX (`$...$` / `$$...$$`) rather than garbled symbols.
     - Tables are valid Markdown tables.
3. **Report Audit Summary**:
   - Present a brief Before/After audit summary (pages converted, word retention %, headings/tables verified, and any manual fixes applied) to the user.
