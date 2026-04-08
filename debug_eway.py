"""
Debug script: Run this to see exactly what OCR text is being extracted from a PDF
and what lines contain E-Way Bill / Expiry related keywords.

Usage:
    python debug_eway.py path/to/your/file.pdf
"""
import sys
import re
import os

# Setup path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    if len(sys.argv) < 2:
        print("Usage: python debug_eway.py <pdf_path>")
        sys.exit(1)

    pdf_path = sys.argv[1]
    print(f"\n{'='*60}")
    print(f"DEBUG: Processing PDF: {pdf_path}")
    print(f"{'='*60}\n")

    # --- Step 1: Get raw OCR text from Google DocAI ---
    try:
        from engine.extractors.client3_format3 import process_document_docai
        import mimetypes
        mime_type, _ = mimetypes.guess_type(pdf_path)
        if not mime_type:
            mime_type = "application/pdf"
        text = process_document_docai(pdf_path, mime_type=mime_type)
        print("[OK] Google DocAI OCR successful")
    except Exception as e:
        print(f"[FAIL] Google DocAI failed: {e}")
        print("Trying Tesseract fallback...")
        try:
            import pytesseract
            from pdf2image import convert_from_path
            pages = convert_from_path(pdf_path, dpi=300)
            text = "\n".join([pytesseract.image_to_string(p, config="--psm 3") for p in pages])
            print("[OK] Tesseract OCR fallback successful")
        except Exception as e2:
            print(f"[FAIL] Tesseract also failed: {e2}")
            sys.exit(1)

    print(f"\n[INFO] Total OCR text length: {len(text)} chars")

    # --- Step 2: Search for E-Way related lines ---
    print(f"\n{'='*60}")
    print("LINES CONTAINING E-WAY / EWB / VALID / EXPIRY KEYWORDS:")
    print(f"{'='*60}")
    keywords = re.compile(r'(?:e[\s.\-]*way|ewb|valid|upto|expiry|until|till|eway|e\.w\.b|ec\s*no)', re.IGNORECASE)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if keywords.search(line):
            # Show context: line before, this line, line after
            ctx_start = max(0, i-1)
            ctx_end = min(len(lines), i+3)
            for j in range(ctx_start, ctx_end):
                marker = ">>>" if j == i else "   "
                print(f"{marker} Line {j:3d}: {lines[j]}")
            print()

    # --- Step 3: Find ALL 12-digit number sequences ---
    print(f"\n{'='*60}")
    print("ALL 12-DIGIT NUMBERS FOUND IN OCR TEXT:")
    print(f"{'='*60}")
    all_digits = re.findall(r'\b(\d{12})\b', re.sub(r'\s', '', text))
    # Also search with spaces stripped per line
    for i, line in enumerate(lines):
        line_clean = re.sub(r'[^0-9]', '', line)
        if len(line_clean) >= 12:
            for j in range(len(line_clean) - 11):
                cand = line_clean[j:j+12]
                if cand not in all_digits:
                    all_digits.append(cand)
    
    if all_digits:
        for n in all_digits:
            print(f"  -> {n}")
    else:
        print("  [NONE FOUND]")

    # --- Step 4: Find ALL date-like patterns ---
    print(f"\n{'='*60}")
    print("ALL DATE-LIKE PATTERNS FOUND IN OCR TEXT:")
    print(f"{'='*60}")
    date_pat = re.compile(r'\b(\d{1,2}[./\- ]\d{1,2}[./\- ]\d{2,4})\b')
    all_dates = date_pat.findall(text)
    for i, line in enumerate(lines):
        for m in date_pat.finditer(line):
            print(f"  Line {i:3d}: {m.group(0)!r:25s}  context: ...{line[max(0,m.start()-30):m.end()+30]}...")

    # --- Step 5: Run the actual extractor and show result ---
    print(f"\n{'='*60}")
    print("ACTUAL EXTRACTION RESULT:")
    print(f"{'='*60}")
    try:
        from engine.extractors.client3_format3 import extract_eway_bill, extract_eway_expiry
        eway_no = extract_eway_bill(text)
        eway_expiry = extract_eway_expiry(text)
        print(f"  E-Way Bill No    : {eway_no}")
        print(f"  E-Way Bill Expiry: {eway_expiry}")
    except Exception as e:
        print(f"  [ERROR] {e}")

    # --- Step 6: Print full raw OCR text ---
    print(f"\n{'='*60}")
    print("FULL RAW OCR TEXT (first 5000 chars):")
    print(f"{'='*60}")
    print(text[:5000])

if __name__ == "__main__":
    main()
