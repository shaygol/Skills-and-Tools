# pdf-to-markdown

Converts PDFs (papers, slides, assignments, reports) to Markdown with `pymupdf4llm`, with an audit before and after the conversion (word retention, leftover broken glyphs, headings and tables).

```
pip install pymupdf4llm
python scripts/pdf_to_md.py document.pdf -o document.md
```

No config file.
