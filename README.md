# PDF to DOCX Converter (v1.0)

A layout-aware, modular Python tool that converts digital PDF files to Word (`.docx`) format, preserving document structure as closely as possible.

---

## Features

- **Heading detection** – Identifies H1/H2/H3 using font-size and bold heuristics relative to the document's body text size.
- **Paragraph grouping** – Groups lines into coherent paragraphs using vertical-gap analysis.
- **Alignment detection** – Detects left, center, and right-aligned text.
- **Table extraction** – Uses pdfplumber's grid detection to reconstruct tables in the DOCX.
- **Image extraction** – Extracts and embeds images from the PDF (PyMuPDF + Pillow).
- **Page breaks** – Inserts Word page breaks between PDF pages.
- **Post-processing** – Removes repeated headers/footers, repairs hyphenated words, and collapses excess blank lines.
- **Graceful degradation** – Skips individual failures (bad images, malformed tables) without crashing.

---

## Requirements

- Python 3.10 or newer
- Libraries listed in `requirements.txt`

---

## Setup

```bash
# 1. Clone this repository
git clone https://github.com/JohnAnnish/pdf_to_word_converter.git
cd pdf_to_word_converter

# 2. (Recommended) Create a virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Usage

### Basic conversion

```bash
python main.py input.pdf output.docx
```

### All options

```
usage: pdf_to_docx [-h] [--keep-headers-footers] [--no-images] [--no-tables] [--verbose]
                   INPUT.pdf OUTPUT.docx

positional arguments:
  INPUT.pdf             Path to the source PDF file
  OUTPUT.docx           Path for the generated DOCX file

options:
  -h, --help            Show this help text and exit
  --keep-headers-footers
                        Include detected running page headers/footers (default: strip them)
  --no-images           Do not extract or embed images
  --no-tables           Do not attempt table extraction
  --verbose, -v         Enable verbose (DEBUG) logging
```

### Examples

```bash
# Convert a report, strip headers/footers (default)
python main.py report.pdf report.docx

# Convert a technical manual, keep running titles
python main.py manual.pdf manual.docx --keep-headers-footers

# Fast conversion of a text-only document
python main.py text_only.pdf output.docx --no-images --no-tables

# Debug a problem
python main.py tricky.pdf tricky.docx --verbose
```

### Use as a Python library

```python
from converter import Converter

c = Converter(
    keep_headers_footers=False,
    extract_images=True,
    extract_tables=True,
)
result = c.convert("input.pdf", "output.docx")
print(result)
# Conversion complete in 2.3s → output.docx
# Pages: 12 | Paragraphs: 87 | Tables: 3 | Images: 5
```

---

## Project Structure

```
pdf_to_docx/
├── main.py              # CLI entry point
├── converter.py         # Pipeline orchestrator
├── parser.py            # PyMuPDF page reader → ParsedPage objects
├── layout_detector.py   # Heading / paragraph / alignment classification
├── text_extractor.py    # Line → paragraph grouper
├── table_extractor.py   # pdfplumber table detection
├── image_extractor.py   # PyMuPDF image extraction
├── docx_builder.py      # python-docx document assembly
├── postprocess.py       # Cleanup pass (de-dup, hyphenation, blanks)
├── utils.py             # Shared helpers (logging, geometry, text)
├── requirements.txt
└── README.md
```

---

## What PDFs work best

| PDF type | Quality |
|---|---|
| Digitally created PDFs (Word → PDF, LaTeX, etc.) | ✅ Best |
| PDFs with clear font-size hierarchy for headings | ✅ Very good |
| PDFs with embedded tables (grid lines) | ✅ Good |
| PDFs with embedded raster images | ✅ Good |
| PDFs with two-column layouts | ⚠️ Partial (single-column output) |
| PDFs with complex overlapping text boxes | ⚠️ May reorder |
| Scanned / image-only PDFs | ❌ Not supported (no OCR in v1) |

---

## Known Limitations (v1)

1. **Scanned PDFs** – No OCR. Text-less scanned PDFs will produce an empty DOCX.
2. **Multi-column layouts** – Text is linearised into one column.
3. **Complex vector graphics** – Diagrams/charts are not rendered; only embedded bitmap images are extracted.
4. **Exact font matching** – The DOCX uses Calibri as default; the original PDF fonts are not embedded.
5. **Complex table spans** – Merged cells and row-spans are not reconstructed.
6. **Right-to-left text** – Arabic, Hebrew, etc. may not render correctly.
7. **No perfect clone** – This is not an Adobe-level conversion; aim is high-quality readable output.

---

## Running the tests

Run the automated regression tests with `python -m unittest discover -v` after installing dependencies. You can also smoke-test locally:

```bash
# Convert any PDF you have
python main.py sample.pdf sample_out.docx --verbose

# Check exit code
echo $?   # 0 = success, 1 = error, 2 = bad arguments
```

To systematically compare quality, use a reference PDF and open the resulting DOCX in Word or LibreOffice.

---

## Version 2 Suggestions

See the bottom of the architecture notes for a full roadmap. Key items:

- **OCR support** via pytesseract for scanned PDFs
- **Multi-column layout** detection using x-coordinate clustering
- **Font embedding** in DOCX (embed matching fonts)
- **Table span reconstruction** (merged cells)
- **Vector diagram rendering** (render page region as image, insert in DOCX)
- **Right-to-left text** support
- **Footnote detection** (small text near bottom of page)
- **List detection** (bullet / numbered list heuristics)
- **Automated test suite** with known PDF → DOCX diff scoring

---

## License

MIT – free to use, modify, and distribute.

## Changelog

### 2026-12-10
- Reject password-protected PDFs with a clear error and close the document before returning; no password entry is supported.
- Use standard Python logging propagation so the CLI's `--verbose` flag controls all converter loggers without duplicate handlers.
- Avoid repeatedly rebuilding accumulated line text while joining PDF spans; retain spacing behavior with regression coverage.

### 2026-12-11
- Honor `--keep-headers-footers` during cleanup; only consider repeated short body text on distinct pages and never remove matching headings or other non-body elements.
- Blank-line collapsing now only removes repeated empty body paragraphs; adjacent image/table placeholders and page breaks remain intact.
- Save DOCX output through a temporary sibling file, replacing the destination only after a successful write; reject output paths that alias the input PDF. Added regression tests for failed and successful saves.

### 2026-12-12
- Corrected solid-color image filtering to measure spatial variation per RGB channel rather than mixing channels; preserve multicolor content and filter solid-color artifacts consistently. Added synthetic image regression tests.

### 2026-12-16
- Extract table rows and bounding boxes from a single detection pass. Skip unreadable tables individually without misplacing later tables; added regression tests.

### 2026-12-20
- Return an independent table mapping on each extraction, so repeated or failed reads cannot reuse stale tables. Added regression tests.
- Reject non-PDF formats even if renamed to `.pdf`; close the opened document before reporting invalid input. Added synthetic document tests.

### 2026-12-21
- Restore the semantic layout detector from the last working implementation; add a synthetic PDF-to-DOCX smoke test that verifies output text.
- Classify header/footer zones by individual line positions instead of a shared block position, preserving body lines in blocks that straddle a margin.
- Flush unreferenced tables and images before leaving their source page instead of appending all assets to the final page. Added DOCX XML ordering coverage.
- Repair only explicit discretionary soft hyphens across paragraphs; preserve ordinary hyphens and page boundaries so real words and list punctuation are not silently altered.

### 2026-12-22
- Continue extracting images on subsequent pages if a page cannot be read, instead of discarding the entire image pass.
- Size embedded images using their actual rendered PDF point dimensions where available, rather than estimating their size solely from pixel resolution.

### 2026-12-23
- Use unrotated crop-box dimensions for layout classification, preventing rotated pages from misclassifying body text as margin text.
- Copy paragraph records before cleanup so whitespace normalization cannot mutate the caller's original extraction or influence later processing runs.

### 2026-12-24
- Skip malformed table rows and continue extracting tables after a page-level failure, retaining usable tables from subsequent pages.
- Construct page boundaries from the actual PDF page count, retaining leading, trailing, and interior blank pages even when the text extractor has no elements for them.

### 2026-12-29
- Validate detected table bounding boxes before passing them to DOCX layout placement. Skip tables with malformed, non-finite, non-numeric, or non-positive bounds while continuing with other tables on the page; added regression coverage.
