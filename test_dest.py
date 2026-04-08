"""Quick test to see what text is around 'Place of Supply' in the OCR output."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from engine.extractors.client6_format6 import extract_destination
import fitz  # PyMuPDF

# Try all recent PDFs in Downloads
import glob
pdfs = glob.glob(r"C:\Users\kaviy\Downloads\*.pdf")

out_lines = []
for pdf_path in pdfs[:3]:  # Test first 3 PDFs
    out_lines.append(f"\n========== PDF: {os.path.basename(pdf_path)} ==========")
    try:
        doc = fitz.open(pdf_path)
        for i, page in enumerate(doc):
            text = page.get_text()
            lines = text.splitlines()
            
            # Find lines around 'Place of Supply'
            for j, line in enumerate(lines):
                if 'place of supply' in line.lower():
                    out_lines.append(f"\n  >>> Found at line {j} in page {i+1}:")
                    for k in range(max(0, j-1), min(len(lines), j+5)):
                        out_lines.append(f"    [{k}]: '{lines[k]}'")
            
            # Full text (first 3000 chars)
            out_lines.append(f"\n  --- Full text page {i+1} (first 3000 chars) ---")
            out_lines.append(repr(text[:3000]))
            
            result = extract_destination(text)
            out_lines.append(f"\n  >>> extract_destination = {result}")
        doc.close()
    except Exception as e:
        out_lines.append(f"  ERROR: {e}")

# Save to file
with open("dest_debug.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines))

print("Done! Output saved to dest_debug.txt")
